import hashlib
import json
import sqlite3
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

from . import auth, database, media
from .archive_response import archive_response
from .processing_lock import participant_guard

router = APIRouter()

AUDIT_FILTER = """(entity_type = 'participant' AND entity_id = :id) OR
    (entity_type = 'message' AND entity_id IN (SELECT id FROM messages WHERE participant_id = :id)) OR
    (entity_type = 'note' AND entity_id IN (SELECT id FROM participant_notes WHERE participant_id = :id)) OR
    (entity_type = 'tag' AND entity_id IN (SELECT id FROM participant_tags WHERE participant_id = :id)) OR
    (entity_type = 'import' AND entity_id IN (SELECT id FROM whatsapp_imports WHERE participant_id = :id)) OR
    (entity_type = 'media' AND entity_id IN (SELECT id FROM media_originals WHERE participant_id = :id)) OR
    (entity_type IN ('translation', 'translations', 'draft', 'drafts') AND entity_id IN
        (SELECT id FROM workflow_artifacts WHERE participant_id = :id)) OR
    (entity_type = 'final_review' AND entity_id IN (SELECT id FROM workflow_final_reviews WHERE participant_id = :id))"""


class DeleteRequest(BaseModel):
    """Confirmation and verified-archive evidence for participant deletion."""
    confirmation: str = Field(min_length=1, max_length=128)
    archive_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    archive_saved: StrictBool


def _snapshot(conn: sqlite3.Connection, participant_id: str):
    """Collect participant records and verified originals for an archive snapshot."""
    participant = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
    if participant is None:
        raise HTTPException(404, "Participant not found")

    def rows(query: str) -> list[dict]:
        """Read participant-scoped rows for one snapshot section."""
        return [dict(row) for row in conn.execute(query, (participant_id,))]

    imports = rows("SELECT * FROM whatsapp_imports WHERE participant_id = ? ORDER BY id")
    originals = []
    for item in imports:
        data = bytes(item.pop("source_bytes"))
        if item["source_removed"]:
            item["source_file"] = None
            continue
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise HTTPException(500, "Stored original import failed its integrity check")
        path = f"originals/{item['id']}.txt"
        item["source_file"] = path
        originals.append((path, data))

    media_rows = rows("""SELECT row_id, id, participant_id, message_id, filename, media_type,
                         size, sha256, created_at FROM media_originals WHERE participant_id = ? ORDER BY id""")
    media_manifest = []
    for item in media_rows:
        media.verify_and_copy(conn, item)
        media_manifest.append({**{key: value for key, value in item.items() if key != "row_id"},
                               "source_file": media.companion_path(item)})

    snapshot = {
        "format": "remote-ethnography-participant-archive",
        "version": 1,
        "participant": dict(participant),
        "messages": rows("SELECT * FROM messages WHERE participant_id = ? ORDER BY id"),
        "imports": imports,
        "media": media_manifest,
        "import_entries": rows("""SELECT e.* FROM whatsapp_import_entries e
            JOIN whatsapp_imports i ON i.id = e.import_id WHERE i.participant_id = ? ORDER BY e.id"""),
        "notes": rows("SELECT * FROM participant_notes WHERE participant_id = ? ORDER BY id"),
        "tags": rows("SELECT * FROM participant_tags WHERE participant_id = ? ORDER BY id"),
        "artifacts": rows("SELECT * FROM workflow_artifacts WHERE participant_id = ? ORDER BY id"),
        "versions": rows("""SELECT v.* FROM workflow_versions v
            JOIN workflow_artifacts a ON a.id = v.artifact_id WHERE a.participant_id = ? ORDER BY v.id"""),
        "final_reviews": rows("SELECT * FROM workflow_final_reviews WHERE participant_id = ? ORDER BY id"),
        "final_actions": rows("""SELECT a.* FROM workflow_final_actions a
            JOIN workflow_final_reviews r ON r.id = a.review_id WHERE r.participant_id = ? ORDER BY a.id"""),
        "conversation_links": rows("""SELECT l.* FROM workflow_conversation_links l
            JOIN workflow_final_reviews r ON r.id = l.review_id WHERE r.participant_id = ? ORDER BY l.review_id"""),
    }
    snapshot["study_revisions"] = [dict(row) for row in conn.execute(
        """SELECT * FROM research_study_revisions WHERE revision_id IN (
            SELECT study_revision_id FROM workflow_artifacts WHERE participant_id = ?
            UNION SELECT study_revision_id FROM workflow_final_reviews WHERE participant_id = ?
        ) ORDER BY revision_id""", (participant_id, participant_id)
    )]
    snapshot["audit_events"] = [dict(row) for row in conn.execute(
        f"SELECT * FROM audit_events WHERE {AUDIT_FILTER} ORDER BY id", {"id": participant_id}
    )]
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return payload, originals, media_rows


@router.post("/{participant_id}/deletion-archive")
def deletion_archive(participant_id: str, _user=Depends(auth.require_csrf)):
    """Create a participant archive and return its snapshot checksum."""
    with database.connection() as conn:
        conn.execute("BEGIN")
        payload, originals, media_rows = _snapshot(conn, participant_id)
        checksum = hashlib.sha256(payload).hexdigest()

        def write_contents(archive: zipfile.ZipFile) -> None:
            """Write participant metadata and original files into the archive."""
            archive.writestr("participant.json", payload)
            for path, data in originals:
                archive.writestr(path, data)
            for item in media_rows:
                media.write_companion(conn, archive, item, media.companion_path(item))

        return archive_response(
            write_contents,
            headers={"X-Participant-Snapshot-SHA256": checksum, "Cache-Control": "no-store",
                     "Content-Disposition": 'attachment; filename="participant-archive.zip"'},
        )


@router.post("/{participant_id}/delete")
@participant_guard
def delete_participant(participant_id: str, request: DeleteRequest, user=Depends(auth.require_csrf)):
    """Delete a participant only after confirmation and fresh archive verification."""
    if not request.archive_saved:
        raise HTTPException(403, "Save and verify the participant archive before deletion")
    with database.connection() as conn:
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("BEGIN IMMEDIATE")
        participant = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
        if participant is None:
            raise HTTPException(404, "Participant not found")
        if request.confirmation != (participant["pseudonym"] or participant_id):
            raise HTTPException(422, "Confirmation does not match the participant")
        payload, _, _ = _snapshot(conn, participant_id)
        if hashlib.sha256(payload).hexdigest() != request.archive_checksum:
            raise HTTPException(409, "Participant data changed. Save a new archive before deleting.")
        conn.execute(f"DELETE FROM audit_events WHERE {AUDIT_FILTER}", {"id": participant_id})
        conn.execute("DELETE FROM workflow_final_actions WHERE review_id IN (SELECT id FROM workflow_final_reviews WHERE participant_id = ?)", (participant_id,))
        conn.execute("DELETE FROM workflow_final_reviews WHERE participant_id = ?", (participant_id,))
        conn.execute("DELETE FROM workflow_versions WHERE artifact_id IN (SELECT id FROM workflow_artifacts WHERE participant_id = ?)", (participant_id,))
        conn.execute("DELETE FROM workflow_artifacts WHERE participant_id = ?", (participant_id,))
        conn.execute("DELETE FROM whatsapp_import_entries WHERE import_id IN (SELECT id FROM whatsapp_imports WHERE participant_id = ?)", (participant_id,))
        for table in ("media_originals", "whatsapp_imports", "participant_notes", "participant_tags", "messages"):
            conn.execute(f"DELETE FROM {table} WHERE participant_id = ?", (participant_id,))
        conn.execute("DELETE FROM participants WHERE id = ?", (participant_id,))
        database.record_audit_event(conn, "participant_permanently_deleted", user["username"])
    return {"deleted": True}
