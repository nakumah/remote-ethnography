import base64
import binascii
import hashlib
import json
import re
import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from . import auth, database

router = APIRouter()
MAX_IMPORT_BYTES = 10 * 1024 * 1024
HEADER = re.compile(
    r"^\[(?P<timestamp>\d{1,2}/\d{1,2}/\d{2,4},\s*"
    r"\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?)\]\s"
    r"(?P<body>.*)$"
)


class ImportRequest(BaseModel):
    """A participant's base64-encoded WhatsApp text export."""
    participant_id: str = Field(min_length=1, max_length=128)
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(max_length=((MAX_IMPORT_BYTES + 2) // 3) * 4)


class ConfirmRequest(BaseModel):
    """Explicit mappings from export sender labels to workspace roles."""
    sender_mapping: dict[str, Literal["participant", "researcher"]]


def parse_whatsapp(text: str) -> tuple[list[dict[str, object]], list[str]]:
    """Parse a decoded WhatsApp text export into source-order entries.

    Recognized bracketed headers supply the raw timestamp and sender label.
    Continuation lines remain with their entry, and unsupported-looking
    headers or an entirely unrecognized format produce warnings. The parser
    does not interpret timestamps or assign participant/researcher roles.

    :param text: Decoded export text; exact source bytes are retained separately.
    :returns: A pair of entry dictionaries and warning strings. Entry fields
        include ``sequence``, ``kind``, ``sender_label``, ``source_timestamp``,
        and ``original_text``.
    """
    entries: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    content: list[str] = []
    recognized = 0
    uncertain = False

    def finish() -> None:
        """Append the accumulated entry without its final line ending."""
        nonlocal current, content
        if current is None:
            return
        original = "".join(content)
        if original.endswith("\r\n"):
            original = original[:-2]
        elif original.endswith(("\n", "\r")):
            original = original[:-1]
        current["original_text"] = original
        entries.append(current)
        current = None
        content = []

    for line in text.splitlines(keepends=True):
        body_line = line.rstrip("\r\n")
        match = HEADER.match(body_line)
        if match:
            finish()
            recognized += 1
            body = match.group("body")
            label, separator, message = body.partition(": ")
            is_message = bool(separator and label and not label.startswith("- "))
            current = {
                "sequence": len(entries),
                "kind": "message" if is_message else "system",
                "sender_label": label if is_message else None,
                "source_timestamp": match.group("timestamp"),
            }
            ending = line[len(body_line):]
            content.append((message if is_message else body) + ending)
        else:
            if re.match(r"^\[\d{1,2}[/.-]\d", body_line):
                uncertain = True
            if current is None:
                current = {
                    "sequence": len(entries),
                    "kind": "system",
                    "sender_label": None,
                    "source_timestamp": None,
                }
            content.append(line)
    finish()
    warnings = []
    if not recognized:
        warnings.append("No supported WhatsApp message headers were found. The original file is retained for review.")
    if uncertain:
        warnings.append("Some lines resemble unsupported message headers. Review the original file before importing.")
    return entries, warnings


def _preview(conn, import_id: str, duplicate: bool = False) -> dict[str, object]:
    """Build the import preview, sender mapping, warnings, and source availability."""
    row = conn.execute(
        "SELECT id, participant_id, filename, sha256, status, warnings, source_removed FROM whatsapp_imports WHERE id = ?",
        (import_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Import not found")
    entries = [
        dict(entry) for entry in conn.execute(
            """SELECT sequence, kind, sender_label, source_timestamp, original_text
               FROM whatsapp_import_entries WHERE import_id = ? ORDER BY sequence""",
            (import_id,),
        )
    ]
    labels = list(dict.fromkeys(
        entry["sender_label"] for entry in entries if entry["sender_label"] is not None
    ))
    mapping = {
        entry["sender_label"]: entry["sender"]
        for entry in conn.execute(
            """SELECT DISTINCT sender_label, sender FROM whatsapp_import_entries
               WHERE import_id = ? AND kind = 'message' AND sender IS NOT NULL""",
            (import_id,),
        )
    }
    return {
        "id": row["id"],
        "participant_id": row["participant_id"],
        "filename": row["filename"],
        "sha256": row["sha256"],
        "status": row["status"],
        "source_available": not bool(row["source_removed"]),
        "duplicate": duplicate,
        "sender_labels": labels,
        "sender_mapping": mapping,
        "warnings": json.loads(row["warnings"]),
        "entries": entries,
    }


@router.post("/whatsapp-text", status_code=status.HTTP_201_CREATED)
def create_import(
    request: ImportRequest,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Stage an original text export for review, reusing an existing identical import."""
    if not request.filename.lower().endswith(".txt"):
        raise HTTPException(status_code=422, detail="Select a .txt WhatsApp export")
    try:
        original = base64.b64decode(request.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="Invalid file encoding")
    if not original:
        raise HTTPException(status_code=422, detail="The file is empty")
    if len(original) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="The file exceeds the 10 MiB import limit")
    try:
        text = original.decode("utf-8-sig")
    except UnicodeDecodeError:
        entries = []
        warnings = ["The file is not UTF-8 encoded. Download the original for review; it cannot be imported."]
    else:
        entries, warnings = parse_whatsapp(text)
    digest = hashlib.sha256(original).hexdigest()
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute(
            "SELECT 1 FROM participants WHERE id = ?", (request.participant_id,)
        ).fetchone() is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        existing = conn.execute(
            "SELECT id, source_removed FROM whatsapp_imports WHERE participant_id = ? AND sha256 = ?",
            (request.participant_id, digest),
        ).fetchone()
        if existing:
            if existing["source_removed"]:
                raise HTTPException(409, "This source was removed after message deletion and cannot be reimported unchanged.")
            return _preview(conn, existing["id"], duplicate=True)
        import_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO whatsapp_imports
               (id, participant_id, filename, sha256, source_bytes, status, warnings, created_at)
               VALUES (?, ?, ?, ?, ?, 'review_required', ?, ?)""",
            (import_id, request.participant_id, request.filename, digest, original,
             json.dumps(warnings), database.current_timestamp()),
        )
        conn.executemany(
            """INSERT INTO whatsapp_import_entries
               (id, import_id, sequence, kind, sender_label, source_timestamp, original_text)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [(str(uuid.uuid4()), import_id, entry["sequence"], entry["kind"],
              entry["sender_label"], entry["source_timestamp"], entry["original_text"])
             for entry in entries],
        )
        database.record_audit_event(conn, "whatsapp_import_created", user["username"], "import", import_id)
        return _preview(conn, import_id)


@router.get("/{import_id}")
def get_import(
    import_id: str,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object]:
    """Return the stored preview for an import."""
    with database.connection() as conn:
        return _preview(conn, import_id)


@router.get("/{import_id}/source")
def download_source(
    import_id: str,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> Response:
    """Download the original import bytes unless the source has been removed."""
    with database.connection() as conn:
        row = conn.execute(
            "SELECT filename, source_bytes, source_removed FROM whatsapp_imports WHERE id = ?", (import_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Import not found")
    if row["source_removed"]:
        raise HTTPException(status_code=410, detail="The original source was removed after message deletion")
    filename = quote(row["filename"], safe="")
    return Response(
        content=row["source_bytes"],
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post("/{import_id}/confirm")
def confirm_import(
    import_id: str,
    request: ConfirmRequest,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Confirm a warning-free import after all sender labels have been mapped."""
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        preview = _preview(conn, import_id)
        if preview["status"] == "confirmed":
            return preview
        if preview["warnings"]:
            raise HTTPException(status_code=409, detail="This import requires review and cannot be confirmed")
        labels = set(preview["sender_labels"])
        if set(request.sender_mapping) != labels:
            raise HTTPException(status_code=422, detail="Map every sender label before confirming")
        conn.execute(
            "UPDATE whatsapp_import_entries SET sender = 'system' WHERE import_id = ? AND kind = 'system'",
            (import_id,),
        )
        for label, sender in request.sender_mapping.items():
            conn.execute(
                "UPDATE whatsapp_import_entries SET sender = ? WHERE import_id = ? AND sender_label = ?",
                (sender, import_id, label),
            )
        conn.execute("UPDATE whatsapp_imports SET status = 'confirmed' WHERE id = ?", (import_id,))
        database.record_audit_event(conn, "whatsapp_import_confirmed", user["username"], "import", import_id)
        return _preview(conn, import_id)
