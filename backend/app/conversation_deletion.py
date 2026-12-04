"""Preview and atomically remove conversation records and dependent data."""

import hashlib
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from . import auth, database
from .processing_lock import participant_guard

router = APIRouter()


def initialize_deletion_schema() -> None:
    """Apply the migration tracking removal of imported source files."""
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version in (5, 6):
            return
        if version != 4:
            raise RuntimeError(f"Cannot apply deletion migration to schema version {version}")
        conn.execute("ALTER TABLE whatsapp_imports ADD COLUMN source_removed INTEGER NOT NULL DEFAULT 0 CHECK(source_removed IN (0, 1))")
        conn.execute("PRAGMA user_version = 5")


class Selection(BaseModel):
    """Specify messages, the entire chat, or a single media file for deletion."""
    kind: Literal["messages", "chat", "media"]
    message_ids: list[str] = Field(default_factory=list, max_length=500)
    media_id: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_selection(self):
        """Enforce the IDs appropriate to the selected deletion kind."""
        if any(not value or len(value) > 128 for value in self.message_ids) or len(self.message_ids) != len(set(self.message_ids)):
            raise ValueError("Message IDs must be unique and nonempty")
        if self.kind == "messages" and (not self.message_ids or self.media_id):
            raise ValueError("Select one or more messages")
        if self.kind == "media" and (not self.media_id or self.message_ids):
            raise ValueError("Select one media file")
        if self.kind == "chat" and (self.message_ids or self.media_id):
            raise ValueError("Clear chat does not accept individual IDs")
        return self


class CommitRequest(Selection):
    """Carry the selected deletion, participant confirmation, and preview checksum."""
    confirmation: str = Field(min_length=1, max_length=128)
    checksum: str = Field(pattern=r"^[a-f0-9]{64}$")


def _plan(conn: sqlite3.Connection, participant_id: str, selection: Selection) -> tuple[dict, str]:
    """Collect affected records and a checksum for a participant-scoped deletion."""
    participant = conn.execute("SELECT id, pseudonym FROM participants WHERE id = ?", (participant_id,)).fetchone()
    if participant is None:
        raise HTTPException(404, "Participant not found")
    manual = {r["id"] for r in conn.execute("SELECT id FROM messages WHERE participant_id = ?", (participant_id,))}
    imports = [dict(r) for r in conn.execute(
        "SELECT id, status, sha256, source_removed FROM whatsapp_imports WHERE participant_id = ?", (participant_id,)
    )]
    imported = [dict(r) for r in conn.execute(
        """SELECT e.id, e.import_id, i.status FROM whatsapp_import_entries e
           JOIN whatsapp_imports i ON i.id = e.import_id WHERE i.participant_id = ?""", (participant_id,)
    )]
    available = manual | {r["id"] for r in imported if r["status"] == "confirmed"}
    if selection.kind == "chat":
        chosen = manual | {r["id"] for r in imported}
    elif selection.kind == "messages":
        chosen = set(selection.message_ids)
        if not chosen <= available:
            raise HTTPException(404, "One or more participant messages no longer exist")
    else:
        chosen = set()
    affected_imports = ({r["id"] for r in imports} if selection.kind == "chat"
                        else {r["import_id"] for r in imported if r["id"] in chosen})
    media_rows = [dict(r) for r in conn.execute(
        "SELECT id, message_id, sha256 FROM media_originals WHERE participant_id = ?", (participant_id,)
    )]
    if selection.kind == "media" and not any(r["id"] == selection.media_id for r in media_rows):
        raise HTTPException(404, "Media not found")
    selected_media = [r for r in media_rows if selection.kind == "chat"
                      or (selection.kind == "media" and r["id"] == selection.media_id)
                      or (r["message_id"] is not None and r["message_id"] in chosen)]
    notes = [r["id"] for r in conn.execute(
        "SELECT id, message_id FROM participant_notes WHERE participant_id = ?", (participant_id,)
    ) if r["message_id"] in chosen]
    artifacts = [dict(r) for r in conn.execute(
        "SELECT id, kind, source_json FROM workflow_artifacts WHERE participant_id = ?", (participant_id,)
    )]
    versions = [dict(r) for r in conn.execute(
        """SELECT v.id, v.artifact_id FROM workflow_versions v JOIN workflow_artifacts a
           ON a.id = v.artifact_id WHERE a.participant_id = ?""", (participant_id,)
    )]
    version_owner = {r["id"]: r["artifact_id"] for r in versions}
    affected_artifacts = set()
    sources = {}
    for artifact in artifacts:
        source = json.loads(artifact["source_json"])
        if not isinstance(source, dict):
            raise HTTPException(500, "Invalid stored workflow provenance")
        sources[artifact["id"]] = source
        if source.get("type") == "message":
            message = source.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("id"), str):
                raise HTTPException(500, "Invalid stored workflow provenance")
            if message["id"] in chosen:
                affected_artifacts.add(artifact["id"])
        elif artifact["kind"] == "draft":
            messages = source.get("messages")
            if not isinstance(messages, list) or any(not isinstance(m, dict) or not isinstance(m.get("id"), str) for m in messages):
                raise HTTPException(500, "Invalid stored workflow provenance")
            if any(m["id"] in chosen for m in messages):
                affected_artifacts.add(artifact["id"])
        elif source.get("type") != "draft":
            raise HTTPException(500, "Invalid stored workflow provenance")
    for artifact in artifacts:
        source = sources[artifact["id"]]
        if source.get("type") == "draft" and version_owner.get(source.get("draft_version_id")) in affected_artifacts:
            affected_artifacts.add(artifact["id"])
    affected_versions = {v["id"] for v in versions if v["artifact_id"] in affected_artifacts}
    reviews = [r["id"] for r in conn.execute(
        """SELECT id, draft_version_id, translation_version_id, participant_translation_version_id
           FROM workflow_final_reviews WHERE participant_id = ?""", (participant_id,)
    ) if any(r[key] in affected_versions for key in ("draft_version_id", "translation_version_id", "participant_translation_version_id"))]
    review_set = set(reviews)
    actions = [r["id"] for r in conn.execute(
        """SELECT a.id, a.review_id FROM workflow_final_actions a
           JOIN workflow_final_reviews r ON r.id = a.review_id WHERE r.participant_id = ?""",
        (participant_id,)
    ) if r["review_id"] in review_set]
    plan = {
        "participant_id": participant_id,
        "confirmation": participant["pseudonym"] or participant_id,
        "kind": selection.kind,
        "messages": sorted(chosen),
        "manual": sorted(chosen & manual),
        "imported": sorted(r["id"] for r in imported if r["id"] in chosen),
        "imports": sorted((r for r in imports if r["id"] in affected_imports), key=lambda r: r["id"]),
        "media": sorted(selected_media, key=lambda r: r["id"]),
        "notes": sorted(notes),
        "artifacts": sorted(affected_artifacts),
        "versions": sorted(affected_versions),
        "reviews": sorted(reviews),
        "actions": sorted(actions),
        "conversation_links": [dict(row) for row in conn.execute(
            """SELECT l.* FROM workflow_conversation_links l
               JOIN workflow_final_reviews r ON r.id = l.review_id
               WHERE r.participant_id = ? ORDER BY l.review_id""", (participant_id,)
        ) if row["review_id"] in review_set],
    }
    checksum = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return plan, checksum


def _summary(plan: dict, checksum: str) -> dict:
    """Summarize deletion impact without including the affected content."""
    return {
        "checksum": checksum, "messages": len(plan["messages"]), "media": len(plan["media"]),
        "notes": len(plan["notes"]), "artifacts": len(plan["artifacts"]), "reviews": len(plan["reviews"]),
        "sources": sum(not item["source_removed"] for item in plan["imports"]),
    }


@router.post("/{participant_id}/deletions/preview")
def preview_deletion(participant_id: str, selection: Selection, _user=Depends(auth.require_csrf)):
    """Return deletion impact and its checksum for researcher review."""
    with database.connection() as conn:
        conn.execute("BEGIN")
        plan, checksum = _plan(conn, participant_id, selection)
    return _summary(plan, checksum)


@router.post("/{participant_id}/deletions/commit")
@participant_guard
def commit_deletion(participant_id: str, request: CommitRequest, user=Depends(auth.require_csrf)):
    """Revalidate the preview and atomically delete selected records and dependents."""
    with database.connection() as conn:
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("BEGIN IMMEDIATE")
        plan, checksum = _plan(conn, participant_id, request)
        if request.confirmation != plan["confirmation"]:
            raise HTTPException(422, "Confirmation does not match the participant")
        if checksum != request.checksum:
            raise HTTPException(409, "The deletion impact changed. Review it again before deleting.")
        conn.execute("CREATE TEMP TABLE deletion_ids (kind TEXT NOT NULL, id TEXT NOT NULL)")
        for kind in ("manual", "imported", "notes", "artifacts", "versions", "reviews", "actions"):
            conn.executemany("INSERT INTO deletion_ids VALUES (?, ?)", ((kind, value) for value in plan[kind]))
        for kind in ("media", "imports"):
            conn.executemany("INSERT INTO deletion_ids VALUES (?, ?)", ((kind, item["id"]) for item in plan[kind]))
        for entity, kind in (("message", "manual"), ("message", "imported"), ("media", "media"),
                             ("note", "notes"), ("translation", "artifacts"), ("translations", "artifacts"),
                             ("draft", "artifacts"), ("drafts", "artifacts"), ("final_review", "reviews")):
            conn.execute("DELETE FROM audit_events WHERE entity_type = ? AND entity_id IN (SELECT id FROM deletion_ids WHERE kind = ?)", (entity, kind))
        for table, kind in (("workflow_final_actions", "actions"), ("workflow_final_reviews", "reviews"),
                            ("workflow_versions", "versions"), ("workflow_artifacts", "artifacts"),
                            ("media_originals", "media"), ("participant_notes", "notes"),
                            ("messages", "manual"), ("whatsapp_import_entries", "imported")):
            conn.execute(f"DELETE FROM {table} WHERE id IN (SELECT id FROM deletion_ids WHERE kind = ?)", (kind,))
        if request.kind == "chat":
            conn.execute("DELETE FROM audit_events WHERE entity_type = 'import' AND entity_id IN (SELECT id FROM deletion_ids WHERE kind = 'imports')")
            conn.execute("DELETE FROM whatsapp_imports WHERE id IN (SELECT id FROM deletion_ids WHERE kind = 'imports')")
        else:
            conn.execute("""UPDATE whatsapp_imports SET source_bytes = X'', source_removed = 1
                            WHERE id IN (SELECT id FROM deletion_ids WHERE kind = 'imports')""")
        database.record_audit_event(conn, f"participant_{request.kind}_deleted", user["username"], "participant", participant_id)
    return {"deleted": True}
