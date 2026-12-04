import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from . import auth, database, media
from .processing_lock import participant_guard

router = APIRouter()


class ParticipantCreate(BaseModel):
    """Fields accepted when creating a participant."""
    pseudonym: str | None = Field(default=None, max_length=120)
    preferred_language: Literal["fr", "en"] = "en"
    consent_status: Literal["unknown", "obtained", "not_obtained", "withdrawn"] = "unknown"


class MessageCreate(BaseModel):
    """A manually entered original message and its optional source timestamp."""
    sender: Literal["participant", "researcher"]
    original_text: str = Field(min_length=1, max_length=100_000)
    source_timestamp: str | None = Field(default=None, max_length=128)
    entry_method: Literal["manual"] = "manual"


class ConsentUpdate(BaseModel):
    """A participant's replacement consent status."""
    consent_status: Literal["unknown", "obtained", "not_obtained", "withdrawn"]


class ParticipantUpdate(BaseModel):
    """Editable participant profile and consent fields."""
    pseudonym: str | None = Field(max_length=120)
    preferred_language: Literal["fr", "en"]
    consent_status: Literal["unknown", "obtained", "not_obtained", "withdrawn"]


def _participant(row) -> dict[str, object]:
    """Convert a participant database row to its API representation."""
    return {
        "id": row["id"],
        "pseudonym": row["pseudonym"],
        "preferred_language": row["preferred_language"],
        "consent_status": row["consent_status"],
        "created_at": row["created_at"],
    }


def _message(row) -> dict[str, object]:
    """Convert a manual or imported message row to its API representation."""
    return {
        "id": row["id"],
        "participant_id": row["participant_id"],
        "sender": row["sender"],
        "original_text": row["original_text"],
        "source_timestamp": row["source_timestamp"],
        "entry_method": row["entry_method"],
        "created_at": row["created_at"],
        "import_id": row["import_id"],
        "source_sequence": row["source_sequence"],
    }


@router.get("")
def list_participants(
    request: Request,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> list[dict[str, object]]:
    """List participants in recorded creation order."""
    auth.validate_local_request(request)
    with database.connection() as conn:
        rows = conn.execute(
            "SELECT id, pseudonym, preferred_language, consent_status, created_at FROM participants ORDER BY created_at, id"
        ).fetchall()
    return [_participant(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_participant(
    participant: ParticipantCreate,
    request: Request,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Create a participant and record the creation in the audit log."""
    auth.validate_local_request(request)
    participant_id = str(uuid.uuid4())
    created_at = database.current_timestamp()
    with database.connection() as conn:
        conn.execute(
            """INSERT INTO participants
               (id, pseudonym, preferred_language, consent_status, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (
                participant_id,
                participant.pseudonym,
                participant.preferred_language,
                participant.consent_status,
                created_at,
            ),
        )
        database.record_audit_event(
            conn,
            "participant_created",
            user["username"],
            "participant",
            participant_id,
        )
        row = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
    return _participant(row)


@router.get("/{participant_id}")
def get_participant(
    participant_id: str,
    request: Request,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object]:
    """Return one participant or report that the record does not exist."""
    auth.validate_local_request(request)
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    return _participant(row)


@router.patch("/{participant_id}/consent")
@participant_guard
def update_consent(
    participant_id: str,
    update: ConsentUpdate,
    request: Request,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Update consent under the participant lock and audit the status change."""
    auth.validate_local_request(request)
    with database.connection() as conn:
        row = conn.execute(
            "SELECT * FROM participants WHERE id = ?", (participant_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        old_status = row["consent_status"]
        conn.execute(
            "UPDATE participants SET consent_status = ? WHERE id = ?",
            (update.consent_status, participant_id),
        )
        database.record_audit_event(
            conn,
            f"participant_consent_changed:{old_status}->{update.consent_status}",
            user["username"],
            "participant",
            participant_id,
        )
        updated = conn.execute(
            "SELECT * FROM participants WHERE id = ?", (participant_id,)
        ).fetchone()
    return _participant(updated)


@router.patch("/{participant_id}")
@participant_guard
def update_participant(
    participant_id: str,
    update: ParticipantUpdate,
    request: Request,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Update profile and consent together without changing source records."""
    auth.validate_local_request(request)
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute(
            "SELECT * FROM participants WHERE id = ?", (participant_id,)
        ).fetchone()
        if previous is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        conn.execute(
            """UPDATE participants SET pseudonym = ?, preferred_language = ?,
               consent_status = ? WHERE id = ?""",
            (update.pseudonym, update.preferred_language, update.consent_status, participant_id),
        )
        database.record_audit_event(conn, "participant_updated", user["username"], "participant", participant_id)
        if previous["consent_status"] != update.consent_status:
            database.record_audit_event(
                conn, f"participant_consent_changed:{previous['consent_status']}->{update.consent_status}",
                user["username"], "participant", participant_id,
            )
        updated = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
    return _participant(updated)


@router.get("/{participant_id}/messages")
def list_messages(
    participant_id: str,
    request: Request,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> list[dict[str, object]]:
    """List manual and confirmed imported originals in recorded source order."""
    auth.validate_local_request(request)
    with database.connection() as conn:
        exists = conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        rows = conn.execute(
            """SELECT id, participant_id, sender, original_text, source_timestamp,
                      entry_method, created_at, NULL AS import_id, NULL AS source_sequence
               FROM messages WHERE participant_id = ?
               UNION ALL
               SELECT e.id, i.participant_id, e.sender, e.original_text, e.source_timestamp,
                      'whatsapp_import', i.created_at, i.id, e.sequence
               FROM whatsapp_import_entries e
               JOIN whatsapp_imports i ON i.id = e.import_id
               WHERE i.participant_id = ? AND i.status = 'confirmed'
               ORDER BY created_at, source_sequence, id""",
            (participant_id, participant_id),
        ).fetchall()
    return [_message(row) for row in rows]


@router.get("/{participant_id}/messages/page")
def list_message_page(
    participant_id: str,
    request: Request,
    q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    selectable: bool = False,
    order: Literal["oldest", "newest"] = "oldest",
    latest: bool = False,
    focus_id: str | None = Query(default=None, max_length=128),
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object]:
    """Page and search originals in oldest- or newest-first recorded order."""
    auth.validate_local_request(request)
    source = """
        SELECT id, participant_id, sender, original_text, source_timestamp,
               entry_method, created_at, NULL AS import_id, NULL AS source_sequence
        FROM messages WHERE participant_id = ?
        UNION ALL
        SELECT e.id, i.participant_id, e.sender, e.original_text, e.source_timestamp,
               'whatsapp_import', i.created_at, i.id, e.sequence
        FROM whatsapp_import_entries e JOIN whatsapp_imports i ON i.id = e.import_id
        WHERE i.participant_id = ? AND i.status = 'confirmed'
    """
    filtered = f"""WITH originals AS ({source}), filtered AS (
        SELECT * FROM originals WHERE (? = 0 OR sender != 'system')
        AND (? = '' OR instr(casefold(original_text), ?) > 0)
    )"""
    needle = q.strip().casefold()
    ordering = "created_at DESC, source_sequence DESC, id DESC" if order == "newest" else "created_at, source_sequence, id"
    params = (participant_id, participant_id, int(selectable), needle, needle)
    with database.connection() as conn:
        conn.create_function("casefold", 1, str.casefold)
        conn.execute("BEGIN")
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        total = conn.execute(f"{filtered} SELECT COUNT(*) FROM filtered", params).fetchone()[0]
        if focus_id:
            target = conn.execute(
                f"""{filtered}, numbered AS (
                    SELECT id, ROW_NUMBER() OVER (ORDER BY {ordering}) - 1 AS position
                    FROM filtered
                ) SELECT position FROM numbered WHERE id = ?""",
                (*params, focus_id),
            ).fetchone()
            if target is None:
                raise HTTPException(status_code=404, detail="Message not found")
            offset = (target["position"] // limit) * limit
        elif latest and order == "newest":
            offset = 0
        elif latest or offset >= total:
            offset = ((total - 1) // limit) * limit if total else 0
        rows = conn.execute(
            f"{filtered} SELECT * FROM filtered ORDER BY {ordering} LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
    return {"items": [_message(row) for row in rows], "total": total, "offset": offset, "limit": limit}


@router.get("/{participant_id}/timeline")
def conversation_timeline(
    participant_id: str,
    q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    latest: bool = False,
    focus_id: str | None = Query(default=None, max_length=128),
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object]:
    """Page messages, unlinked media, and attached final reviews in recorded order."""
    source = """WITH timeline AS (
        SELECT 'message' AS kind, id, participant_id, sender, original_text, source_timestamp,
               entry_method, created_at, NULL AS import_id, NULL AS source_sequence
        FROM messages WHERE participant_id = ?
        UNION ALL
        SELECT 'message', e.id, i.participant_id, e.sender, e.original_text, e.source_timestamp,
               'whatsapp_import', i.created_at, i.id, e.sequence
        FROM whatsapp_import_entries e JOIN whatsapp_imports i ON i.id = e.import_id
        WHERE i.participant_id = ? AND i.status = 'confirmed'
        UNION ALL
        SELECT 'media', id, participant_id, NULL, NULL, NULL, NULL, created_at, NULL, NULL
        FROM media_originals WHERE participant_id = ? AND message_id IS NULL
        UNION ALL
        SELECT 'final_review', r.id, r.participant_id, NULL, r.french_text, NULL, NULL,
               l.created_at, NULL, NULL
        FROM workflow_conversation_links l JOIN workflow_final_reviews r ON r.id = l.review_id
        WHERE r.participant_id = ?
    ), filtered AS (
        SELECT * FROM timeline WHERE (? = '' OR
            (kind IN ('message', 'final_review') AND instr(casefold(original_text), ?) > 0))
    )"""
    needle = q.strip().casefold()
    params = (participant_id, participant_id, participant_id, participant_id, needle, needle)
    with database.connection() as conn:
        conn.create_function("casefold", 1, str.casefold)
        conn.execute("BEGIN")
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(404, "Participant not found")
        total = conn.execute(f"{source} SELECT COUNT(*) FROM filtered", params).fetchone()[0]
        if focus_id:
            target = conn.execute(
                f"""{source}, numbered AS (
                    SELECT id, ROW_NUMBER() OVER (ORDER BY created_at, source_sequence, id) - 1 AS position
                    FROM filtered
                ) SELECT position FROM numbered WHERE id = ?""", (*params, focus_id)
            ).fetchone()
            if target is None:
                raise HTTPException(404, "Message not found")
            offset = (target["position"] // limit) * limit
        elif latest or offset >= total:
            offset = ((total - 1) // limit) * limit if total else 0
        rows = conn.execute(
            f"{source} SELECT * FROM filtered ORDER BY created_at, source_sequence, id LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
        message_ids = [row["id"] for row in rows if row["kind"] == "message"]
        standalone_ids = [row["id"] for row in rows if row["kind"] == "media"]
        media_rows = []
        if message_ids or standalone_ids:
            message_placeholders = ",".join("?" for _ in message_ids) or "NULL"
            media_placeholders = ",".join("?" for _ in standalone_ids) or "NULL"
            media_rows = conn.execute(
                f"""SELECT id, participant_id, message_id, filename, media_type, size, sha256, created_at
                    FROM media_originals WHERE participant_id = ?
                    AND (message_id IN ({message_placeholders}) OR id IN ({media_placeholders}))
                    ORDER BY created_at, id""", (participant_id, *message_ids, *standalone_ids)
            ).fetchall()
        attachments = [media._metadata(row) for row in media_rows]
        items = []
        for row in rows:
            if row["kind"] == "message":
                items.append({"kind": "message", "message": _message(row),
                              "media": [item for item in attachments if item["message_id"] == row["id"]]})
            elif row["kind"] == "final_review":
                items.append({"kind": "final_review", "review": {
                    "id": row["id"], "french_text": row["original_text"], "attached_at": row["created_at"],
                }})
            else:
                items.append({"kind": "media", "media": next(item for item in attachments if item["id"] == row["id"])})
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.post("/{participant_id}/messages", status_code=status.HTTP_201_CREATED)
def create_message(
    participant_id: str,
    message: MessageCreate,
    request: Request,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Save a manual original message for an existing participant."""
    auth.validate_local_request(request)
    message_id = str(uuid.uuid4())
    created_at = database.current_timestamp()
    with database.connection() as conn:
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        conn.execute(
            """INSERT INTO messages
               (id, participant_id, sender, original_text, source_timestamp, entry_method, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                message_id,
                participant_id,
                message.sender,
                message.original_text,
                message.source_timestamp,
                message.entry_method,
                created_at,
            ),
        )
        database.record_audit_event(
            conn,
            "message_created",
            user["username"],
            "message",
            message_id,
        )
        row = conn.execute(
            """SELECT *, NULL AS import_id, NULL AS source_sequence
               FROM messages WHERE id = ?""",
            (message_id,),
        ).fetchone()
    return _message(row)
