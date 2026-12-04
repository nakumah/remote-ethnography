import hashlib
import io
import json
import os
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from docx import Document
from docx.shared import Inches
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool, field_validator
from PIL import Image, UnidentifiedImageError
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as PDFImage, Preformatted, SimpleDocTemplate

from . import auth, database, media
from .archive_response import archive_response

router = APIRouter()
MAX_EXPORT_BYTES = 100 * 1024 * 1024
MAX_EMBED_BYTES = 10 * 1024 * 1024
MAX_EMBED_PIXELS = 20_000_000


class PreviewRequest(BaseModel):
    """Participant IDs and document format for an export preview."""
    participant_ids: list[str] = Field(min_length=1, max_length=50)
    format: Literal["txt", "docx", "pdf"]

    @field_validator("participant_ids")
    @classmethod
    def valid_participants(cls, values):
        """Require distinct canonical participant UUIDs."""
        if any(not value or len(value) > 128 for value in values) or len(values) != len(set(values)):
            raise ValueError("Participant IDs must be unique and nonempty")
        for value in values:
            try:
                if str(UUID(value)) != value:
                    raise ValueError
            except ValueError:
                raise ValueError("Participant IDs must be canonical UUIDs") from None
        return values


class DownloadRequest(PreviewRequest):
    """A confirmed export request bound to a preview checksum."""
    checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


def _snapshot(conn, request: PreviewRequest):
    """Build the participant export manifest and its checksum from a database snapshot."""
    documents = []
    originals = []
    media_files = []
    studies = [dict(row) for row in conn.execute(
        "SELECT * FROM research_study_revisions ORDER BY revision"
    )]
    for participant_id in request.participant_ids:
        participant = conn.execute("SELECT * FROM participants WHERE id = ?", (participant_id,)).fetchone()
        if participant is None:
            raise HTTPException(404, "Participant not found")
        lines = [
            "Remote Ethnography Research Workspace",
            f"Participant ID: {participant['id']}",
            f"Pseudonym: {participant['pseudonym'] or '(none)'}",
            f"Preferred language: {participant['preferred_language']}",
            f"Consent status: {participant['consent_status']}",
            f"Participant created: {participant['created_at']}",
            "",
            "STUDY CONTEXT REVISIONS",
        ]
        if not studies:
            lines.append("(none)")
        for study in studies:
            lines.extend([
                f"Revision {study['revision']} | ID: {study['revision_id']} | Created: {study['created_at']}",
                *[f"{name.replace('_', ' ').capitalize()}: {study[name]}" for name in (
                    "title", "research_question", "description", "goals", "topics_to_explore",
                    "topics_to_avoid", "desired_tone",
                )],
                "",
            ])
        lines.extend(["", "ORIGINAL MESSAGES"])
        messages = conn.execute(
            """SELECT id, sender, original_text, source_timestamp, entry_method, created_at,
                      NULL AS import_id, NULL AS source_sequence
               FROM messages WHERE participant_id = ?
               UNION ALL
               SELECT e.id, e.sender, e.original_text, e.source_timestamp, 'whatsapp_import',
                      i.created_at, i.id, e.sequence
               FROM whatsapp_import_entries e JOIN whatsapp_imports i ON i.id = e.import_id
               WHERE i.participant_id = ? AND i.status = 'confirmed'
               ORDER BY created_at, source_sequence, id""", (participant_id, participant_id)
        ).fetchall()
        if not messages:
            lines.append("(none)")
        for message in messages:
            lines.extend([
                f"Message ID: {message['id']} | Sender: {message['sender']} | Entry: {message['entry_method']}",
                f"Source timestamp: {message['source_timestamp'] or '(not provided)'} | Recorded: {message['created_at']}",
                f"Import ID: {message['import_id'] or '(none)'} | Source sequence: {message['source_sequence'] if message['source_sequence'] is not None else '(none)'}",
                message["original_text"],
                "",
            ])
        lines.extend(["", "RESEARCH NOTES"])
        notes = conn.execute(
            "SELECT * FROM participant_notes WHERE participant_id = ? ORDER BY created_at, id",
            (participant_id,),
        ).fetchall()
        if not notes:
            lines.append("(none)")
        for note in notes:
            lines.extend([
                f"Note ID: {note['id']} | Message ID: {note['message_id'] or '(none)'} | Recorded: {note['created_at']}",
                note["text"], "",
            ])
        lines.extend(["", "PARTICIPANT TAGS"])
        tags = conn.execute(
            "SELECT name FROM participant_tags WHERE participant_id = ? ORDER BY created_at, id",
            (participant_id,),
        ).fetchall()
        if tags:
            lines.extend(row["name"] for row in tags)
        else:
            lines.append("(none)")
        lines.extend(["", "APPROVED TRANSLATION AND DRAFT VERSIONS"])
        versions = conn.execute(
            """SELECT a.id AS artifact_id, a.kind, a.provider, a.model, a.study_revision_id,
                      a.source_json, v.id AS version_id, v.version, v.text, v.metadata_json, v.created_at
               FROM workflow_artifacts a JOIN workflow_versions v ON v.artifact_id = a.id
               WHERE a.participant_id = ? AND v.status = 'approved'
               ORDER BY a.created_at, a.id, v.version""", (participant_id,)
        ).fetchall()
        if not versions:
            lines.append("(none)")
        for version in versions:
            source = json.loads(version["source_json"])
            source_ids = [message["id"] for message in source.get("messages", [])]
            if source.get("type") == "message":
                source_ids.append(source["message"]["id"])
            if source.get("type") == "draft":
                source_ids.append(source["draft_version_id"])
            metadata = json.loads(version["metadata_json"])
            lines.extend([
                f"{version['kind'].capitalize()} artifact ID: {version['artifact_id']} | Version: {version['version']} | Version ID: {version['version_id']}",
                f"Provider: {version['provider']} | Model: {version['model']} | Study revision ID: {version['study_revision_id']}",
                f"Source IDs: {', '.join(source_ids) or '(none)'} | Approved: {version['created_at']}",
                f"Source language: {source.get('source_language', '(not specified)')} | Target language: {source.get('target_language', '(not specified)')}",
                version["text"], "",
            ])
            if version["kind"] == "draft":
                lines.extend([
                    "Provider-generated metadata (not independently approved):",
                    f"Rationale: {metadata.get('rationale', '')}",
                    f"Suggested tags: {', '.join(metadata.get('tags', []))}",
                    f"Uncertainty: {metadata.get('uncertainty', '')}",
                    f"Missing context: {metadata.get('missing_context', '')}",
                    "",
                ])
        lines.extend(["", "FINAL SENT RESPONSES"])
        sent = conn.execute(
            """SELECT r.*, a.sent_at, a.created_at AS recorded_at, a.note
               FROM workflow_final_reviews r JOIN workflow_final_actions a ON a.review_id = r.id
               WHERE r.participant_id = ? AND a.action = 'sent'
               ORDER BY a.created_at, a.id""", (participant_id,)
        ).fetchall()
        if not sent:
            lines.append("(none)")
        for item in sent:
            lines.extend([
                f"Review ID: {item['id']} | Draft version ID: {item['draft_version_id']} | Study revision ID: {item['study_revision_id']}",
                f"French translation version ID: {item['translation_version_id'] or '(manual)'} | Source English translation version ID: {item['participant_translation_version_id'] or '(none)'}",
                f"Approved: {item['created_at']} | Sent: {item['sent_at']} | Recorded: {item['recorded_at']}",
                item["french_text"],
                f"Send note: {item['note'] or '(none)'}",
                "",
            ])
        lines.extend(["", "ORIGINAL IMPORT FILES"])
        imports = conn.execute(
            """SELECT id, filename, sha256, status, created_at, source_bytes, source_removed
               FROM whatsapp_imports WHERE participant_id = ? ORDER BY created_at, id""",
            (participant_id,),
        ).fetchall()
        if not imports:
            lines.append("(none)")
        for item in imports:
            if item["source_removed"]:
                lines.append(f"Original source removed after message deletion | Import ID: {item['id']} | Original name: {item['filename']} | SHA-256: {item['sha256']}")
                continue
            data = bytes(item["source_bytes"])
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise HTTPException(500, "Stored original import failed its integrity check")
            path = f"originals/{participant_id}/{item['id']}.txt"
            lines.append(f"{path} | Original name: {item['filename']} | SHA-256: {item['sha256']} | Status: {item['status']} | Recorded: {item['created_at']}")
            originals.append((path, data))
        lines.extend(["", "ORIGINAL MEDIA FILES"])
        attachments = [dict(row) for row in conn.execute(
            """SELECT row_id, id, participant_id, message_id, filename, media_type, size, sha256, created_at
               FROM media_originals WHERE participant_id = ? ORDER BY created_at, id""", (participant_id,)
        )]
        if not attachments:
            lines.append("(none)")
        for item in attachments:
            media.verify_and_copy(conn, item)
            path = f"originals/{participant_id}/{media.companion_path(item)}"
            embed = request.format != "txt" and _embeddable_image(conn, item) is not None
            lines.append(
                f"{path} | Original name: {item['filename']} | Type: {item['media_type']} | "
                f"Size: {item['size']} | SHA-256: {item['sha256']} | "
                f"Message ID: {item['message_id'] or '(none)'} | Recorded: {item['created_at']} | "
                f"Embedded: {'yes' if embed else 'no'}"
            )
            media_files.append((participant_id, path, item, embed))
        lines.extend(["", "Unapproved and rejected generated versions and unsent final reviews are excluded."])
        documents.append({"participant_id": participant_id, "text": "\n".join(lines) + "\n"})
    total = sum(len(item["text"].encode("utf-8")) for item in documents) + sum(len(data) for _, data in originals)
    if total > MAX_EXPORT_BYTES:
        raise HTTPException(413, "Export exceeds the 100 MiB uncompressed content limit; select fewer participants")
    manifest = {
        "format": request.format,
        "documents": documents,
        "originals": (
            [{"path": path, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)} for path, data in originals]
            + [{"path": path, "sha256": item["sha256"], "size": item["size"]} for _, path, item, _ in media_files]
        ),
    }
    checksum = hashlib.sha256(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return manifest, checksum, originals, media_files


def _embeddable_image(conn, item: dict) -> tuple[bytes, tuple[int, int]] | None:
    """Return a verified, size-limited JPEG or PNG suitable for document embedding."""
    if item["media_type"] not in ("image/jpeg", "image/png") or item["size"] > MAX_EMBED_BYTES:
        return None
    with conn.blobopen("media_originals", "data", item["row_id"], readonly=True) as blob:
        data = blob.read()
    try:
        with Image.open(io.BytesIO(data)) as image:
            dimensions = image.size
            if image.format not in ("JPEG", "PNG") or dimensions[0] * dimensions[1] > MAX_EMBED_PIXELS:
                return None
            image.verify()
        return data, dimensions
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None


@lru_cache(maxsize=1)
def _pdf_font():
    """Find and register a supported monospace font for PDF exports."""
    candidates = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "consola.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            font = TTFont("ResearchExport", str(path))
            pdfmetrics.registerFont(font)
            return font
    raise HTTPException(503, "PDF export font is unavailable")


def _validate_document_text(text: str, format: str):
    """Reject characters unsupported by the requested document format or PDF font."""
    invalid = next((ord(char) for char in text if (
        (ord(char) < 32 and char not in ("\n\r\t" if format == "docx" else "\n\r"))
        or 0xD800 <= ord(char) <= 0xDFFF
        or ord(char) in (0xFFFE, 0xFFFF)
    )), None)
    if format in ("docx", "pdf") and invalid is not None:
        raise HTTPException(422, f"{format.upper()} cannot represent control character U+{invalid:04X}; use text export")
    if format == "pdf":
        widths = _pdf_font().face.charWidths
        missing = next((ord(char) for char in text if char not in "\n\r" and ord(char) not in widths), None)
        if missing is not None:
            raise HTTPException(422, f"PDF font cannot represent U+{missing:04X}; use Word or text export")


def _render(text: str, format: str, images: list[tuple[str, bytes, tuple[int, int]]] | None = None) -> bytes:
    """Render export text and eligible images as text, Word, or PDF bytes."""
    _validate_document_text(text, format)
    if format == "txt":
        return text.encode("utf-8")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    output = io.BytesIO()
    if format == "docx":
        document = Document()
        for line in text.split("\n"):
            document.add_paragraph(line)
        for path, data, _ in images or []:
            document.add_paragraph(f"Original image: {path}")
            document.add_picture(io.BytesIO(data), width=Inches(5))
        document.save(output)
    else:
        style = ParagraphStyle("research", fontName="ResearchExport", fontSize=9, leading=12)
        story = [Preformatted(text, style, maxLineLength=75)]
        for path, data, (width, height) in images or []:
            scale = min(400 / width, 350 / height, 1)
            story.extend([Preformatted(f"Original image: {path}", style, maxLineLength=75),
                          PDFImage(io.BytesIO(data), width=width * scale, height=height * scale)])
        SimpleDocTemplate(output).build(story)
    return output.getvalue()


@router.post("/exports/preview")
def preview_export(request: PreviewRequest, _user=Depends(auth.require_csrf)):
    """Return the export manifest and checksum for review before download.

    The request selects one to 50 distinct participant IDs and a document
    format. The returned checksum binds a later download to this snapshot.
    Preview is a POST and requires the authenticated session and CSRF token.
    """
    with database.connection() as conn:
        conn.execute("BEGIN")
        manifest, checksum, _, _ = _snapshot(conn, request)
    for document in manifest["documents"]:
        _validate_document_text(document["text"], request.format)
    return {**manifest, "checksum": checksum}


@router.post("/exports")
def download_export(request: DownloadRequest, user=Depends(auth.require_csrf)):
    """Create an archive only when the confirmed preview checksum is current.

    :returns: A streamed, unencrypted ZIP containing participant documents
        and available original import and media files.
    :raises: HTTP 403 without confirmation; 409 if the data no
        longer matches the preview checksum.
    """
    if not request.confirmed:
        raise HTTPException(403, "Explicit export confirmation required")
    with database.connection() as conn:
        conn.execute("BEGIN")
        manifest, checksum, originals, media_files = _snapshot(conn, request)
        if checksum != request.checksum:
            raise HTTPException(409, "Export content changed; preview again before downloading")

        def write_contents(archive: zipfile.ZipFile) -> None:
            """Write participant documents and their original companion files."""
            for document in manifest["documents"]:
                images = []
                for participant_id, path, item, embed in media_files:
                    if participant_id == document["participant_id"] and embed:
                        image = _embeddable_image(conn, item)
                        if image is None:
                            raise HTTPException(500, "Stored original image could not be embedded")
                        images.append((path, *image))
                archive.writestr(f"documents/{document['participant_id']}.{request.format}",
                                 _render(document["text"], request.format, images))
            for path, data in originals:
                archive.writestr(path, data)
            for _, path, item, _ in media_files:
                media.write_companion(conn, archive, item, path)

        response = archive_response(
            write_contents,
            headers={"Content-Disposition": 'attachment; filename="research-export.zip"', "Cache-Control": "no-store"},
        )
    try:
        with database.connection() as audit_conn:
            database.record_audit_event(audit_conn, "export_created", user["username"], "export", None)
    except BaseException:
        response.file.close()
        raise
    return response
