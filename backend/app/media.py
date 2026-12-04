"""Participant-owned originals; no media analysis or external calls."""

import hashlib
import os
import re
import sqlite3
import tempfile
import uuid
import zipfile
from collections.abc import Iterator
from typing import BinaryIO
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from . import auth, database
from .processing_lock import participant_guard

router = APIRouter()
CHUNK_SIZE = 1024 * 1024
MEDIA_TYPES = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif",
    "image/webp": ".webp", "image/heic": ".heic", "image/heif": ".heif",
    "audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/opus": ".opus",
    "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/webm": ".webm",
    "audio/3gpp": ".3gp", "video/3gpp": ".3gp",
    "video/mp4": ".mp4", "video/webm": ".webm", "video/ogg": ".ogv",
    "video/quicktime": ".mov",
}


def initialize_media_tables() -> None:
    """Apply the media-originals migration when the core schema is at version 3."""
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version in (4, 5, 6):
            return
        if version != 3:
            raise RuntimeError(f"Cannot apply media migration to schema version {version}")
        conn.execute("""CREATE TABLE media_originals (
            row_id INTEGER PRIMARY KEY,
            id TEXT NOT NULL UNIQUE,
            participant_id TEXT NOT NULL REFERENCES participants(id),
            message_id TEXT,
            filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            size INTEGER NOT NULL CHECK(size > 0),
            sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            data BLOB NOT NULL
        )""")
        conn.execute("CREATE INDEX media_participant_idx ON media_originals(participant_id, created_at, id)")
        conn.execute("CREATE INDEX media_message_idx ON media_originals(participant_id, message_id)")
        conn.execute("""CREATE TRIGGER media_originals_no_update BEFORE UPDATE ON media_originals
            BEGIN SELECT RAISE(ABORT, 'media originals are immutable'); END""")
        conn.execute("PRAGMA user_version = 4")


def size_limit() -> int:
    """Read and validate the configured maximum size of one media upload."""
    try:
        limit = int(os.environ.get("RESEARCH_ETHNOGRAPHY_MEDIA_MAX_BYTES", str(250 * 1024 * 1024)))
        if limit <= 0 or limit > 900 * 1024 * 1024:
            raise ValueError
    except ValueError as exc:
        raise HTTPException(500, "Invalid media size limit configuration") from exc
    return limit


def _metadata(row: sqlite3.Row) -> dict:
    """Return media metadata without the stored original bytes."""
    return {key: row[key] for key in ("id", "participant_id", "message_id", "filename", "media_type", "size", "sha256", "created_at")}


def companion_path(row: dict) -> str:
    """Build the archive path for a media original from its ID and MIME type."""
    return f"media/{row['id']}{MEDIA_TYPES[row['media_type']]}"


def verify_and_copy(conn: sqlite3.Connection, row: dict, output: BinaryIO | None = None) -> None:
    """Verify exact original bytes, optionally copying them to a ZIP entry."""
    digest = hashlib.sha256()
    with conn.blobopen("media_originals", "data", row["row_id"], readonly=True) as blob:
        if len(blob) != row["size"]:
            raise HTTPException(500, "Stored original media failed its integrity check")
        while chunk := blob.read(CHUNK_SIZE):
            digest.update(chunk)
            if output is not None:
                output.write(chunk)
    if digest.hexdigest() != row["sha256"]:
        raise HTTPException(500, "Stored original media failed its integrity check")


def write_companion(conn: sqlite3.Connection, archive: zipfile.ZipFile, row: dict, path: str) -> None:
    """Verify and stream an original into its archive entry."""
    with archive.open(path, "w", force_zip64=True) as entry:
        verify_and_copy(conn, row, entry)


@participant_guard
def _store(participant_id: str, message_id: str | None, filename: str, media_type: str,
           size: int, digest: str, file: BinaryIO, actor: str) -> dict:
    """Store verified bytes atomically after checking participant and message ownership."""
    media_id = str(uuid.uuid4())
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(404, "Participant not found")
        if message_id and conn.execute(
            """SELECT 1 FROM messages WHERE id = ? AND participant_id = ?
               UNION ALL SELECT 1 FROM whatsapp_import_entries e
               JOIN whatsapp_imports i ON i.id = e.import_id
               WHERE e.id = ? AND i.participant_id = ? AND i.status = 'confirmed'""",
            (message_id, participant_id, message_id, participant_id),
        ).fetchone() is None:
            raise HTTPException(404, "Participant message not found")
        cursor = conn.execute(
            """INSERT INTO media_originals
               (id, participant_id, message_id, filename, media_type, size, sha256, created_at, data)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, zeroblob(?))""",
            (media_id, participant_id, message_id, filename, media_type, size, digest, database.current_timestamp(), size),
        )
        file.seek(0)
        written = 0
        copied_digest = hashlib.sha256()
        with conn.blobopen("media_originals", "data", cursor.lastrowid) as blob:
            while chunk := file.read(CHUNK_SIZE):
                written += len(chunk)
                copied_digest.update(chunk)
                blob.write(chunk)
        if written != size or copied_digest.hexdigest() != digest:
            raise HTTPException(500, "Media upload failed its integrity check")
        database.record_audit_event(conn, "media_original_added", actor, "media", media_id)
        row = conn.execute("""SELECT id, participant_id, message_id, filename, media_type,
                              size, sha256, created_at FROM media_originals WHERE id = ?""",
                           (media_id,)).fetchone()
        return _metadata(row)


@router.get("/{participant_id}/media-limit")
def media_limit(participant_id: str, _user=Depends(auth.require_authenticated_user)):
    """Return the upload limit for an existing participant."""
    with database.connection() as conn:
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(404, "Participant not found")
    return {"max_bytes": size_limit()}


@router.get("/{participant_id}/media")
def list_media(
    participant_id: str, q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0), limit: int = Query(default=24, ge=1, le=100),
    media_type: str = Query(default="", max_length=100),
    _user=Depends(auth.require_authenticated_user),
):
    """List a participant's media with filename and MIME filters applied before paging."""
    if media_type and media_type not in MEDIA_TYPES and media_type not in ("image", "audio", "video"):
        raise HTTPException(422, "Unsupported media type filter")
    needle = q.strip().casefold()
    with database.connection() as conn:
        conn.create_function("casefold", 1, str.casefold)
        conn.execute("BEGIN")
        if conn.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone() is None:
            raise HTTPException(404, "Participant not found")
        where = """participant_id = ? AND (? = '' OR instr(casefold(filename), ?) > 0)
                   AND (? = '' OR media_type = ? OR substr(media_type, 1, instr(media_type, '/') - 1) = ?)"""
        params = (participant_id, needle, needle, media_type, media_type, media_type)
        total = conn.execute(f"SELECT COUNT(*) FROM media_originals WHERE {where}", params).fetchone()[0]
        if offset >= total:
            offset = ((total - 1) // limit) * limit if total else 0
        rows = conn.execute(
            f"""SELECT id, participant_id, message_id, filename, media_type, size, sha256, created_at
                FROM media_originals WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?""",
            (*params, limit, offset),
        ).fetchall()
    return {"items": [_metadata(row) for row in rows], "total": total, "offset": offset, "limit": limit}


@router.post("/{participant_id}/media", status_code=201)
async def upload_media(
    participant_id: str, request: Request,
    x_media_filename: str = Header(), x_media_type: str = Header(),
    x_media_message_id: str | None = Header(default=None),
    user=Depends(auth.require_csrf),
):
    """Validate and stage original bytes before storing them with their SHA-256 digest."""
    media_type = x_media_type.lower()
    if media_type not in MEDIA_TYPES:
        raise HTTPException(415, "Unsupported media type")
    try:
        filename = unquote(x_media_filename, encoding="utf-8", errors="strict")
    except UnicodeError as exc:
        raise HTTPException(422, "Invalid media filename") from exc
    if not filename or len(filename) > 255 or any(ord(c) < 32 or ord(c) == 127 for c in filename):
        raise HTTPException(422, "Invalid media filename")
    if x_media_message_id is not None and (not x_media_message_id or len(x_media_message_id) > 128):
        raise HTTPException(422, "Invalid message ID")
    limit = size_limit()
    length = request.headers.get("content-length")
    if length:
        try:
            if int(length) < 0:
                raise ValueError
            if int(length) > limit:
                raise HTTPException(413, "Media exceeds the configured per-file size limit")
        except ValueError as exc:
            raise HTTPException(400, "Invalid content length") from exc
    digest = hashlib.sha256()
    size = 0
    with tempfile.TemporaryFile(dir=database.data_directory(), mode="w+b") as file:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, "Media exceeds the configured per-file size limit")
            digest.update(chunk)
            await run_in_threadpool(file.write, chunk)
        if not size:
            raise HTTPException(422, "Media file is empty")
        return await run_in_threadpool(
            _store, participant_id, x_media_message_id, filename, media_type, size,
            digest.hexdigest(), file, user["username"],
        )


class MediaResponse(StreamingResponse):
    """Stream a range of a SQLite media blob and release its resources."""

    def __init__(self, conn: sqlite3.Connection, blob: sqlite3.Blob, start: int,
                 length: int, status_code: int, headers: dict[str, str], media_type: str):
        """Configure the streaming response for the requested blob range."""
        self.conn, self.blob = conn, blob
        super().__init__(self._chunks(start, length), status_code=status_code,
                         headers=headers, media_type=media_type)

    def _chunks(self, start: int, length: int) -> Iterator[bytes]:
        """Yield the requested range in bounded chunks and detect truncated blobs."""
        self.blob.seek(start)
        while length:
            chunk = self.blob.read(min(CHUNK_SIZE, length))
            if not chunk:
                raise RuntimeError("Stored original media ended unexpectedly")
            length -= len(chunk)
            yield chunk

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Send the response and close the blob and connection on completion."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.blob.close()
            self.conn.close()


@router.get("/{participant_id}/media/{media_id}")
def get_media(participant_id: str, media_id: str, request: Request,
              _user=Depends(auth.require_authenticated_user)):
    """Stream a participant-owned original, supporting a single byte range."""
    conn = sqlite3.connect(database.database_path(), timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN")
        row = conn.execute("SELECT row_id, media_type, size FROM media_originals WHERE id = ? AND participant_id = ?",
                           (media_id, participant_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Media not found")
        size = row["size"]
        start, end, status = 0, size - 1, 200
        value = request.headers.get("range")
        if value:
            match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", value.strip())
            if not match or not any(match.groups()):
                raise HTTPException(416, "Invalid media range", headers={"Content-Range": f"bytes */{size}"})
            first, last = match.groups()
            if not first:
                suffix = int(last)
                start = max(size - suffix, 0)
            else:
                start = int(first)
            end = min(int(last), size - 1) if first and last else size - 1
            if start >= size or start > end:
                raise HTTPException(416, "Invalid media range", headers={"Content-Range": f"bytes */{size}"})
            status = 206
        headers = {
            "Accept-Ranges": "bytes", "Content-Length": str(end - start + 1),
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Content-Disposition": "inline",
        }
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        blob = conn.blobopen("media_originals", "data", row["row_id"], readonly=True)
        if len(blob) != size:
            blob.close()
            raise HTTPException(500, "Stored original media failed its integrity check")
        return MediaResponse(conn, blob, start, end - start + 1, status, headers, row["media_type"])
    except BaseException:
        conn.close()
        raise
