"""Authenticated workspace snapshots and non-destructive recovery."""

import base64
import binascii
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import BinaryIO, Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictBool
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from . import auth, database, media
from .processing_lock import workspace_provider_guard

router = APIRouter()
MAGIC = b"REBACK1\n"
HEADER_SIZE = 8 + 16 + 12 * 3 + 48 * 2
CHUNK_SIZE = 1024 * 1024
MAX_PLAINTEXT_BYTES = 2**36 - 32


class BackupRequest(BaseModel):
    """Passphrase and optional study-deletion purpose for an encrypted backup."""
    passphrase: str = Field(min_length=12, max_length=512)
    for_study_deletion: StrictBool = False


class StudyDeleteRequest(BaseModel):
    """Confirmation and verified backup evidence for study deletion."""
    confirmation: str = Field(min_length=1, max_length=500)
    backup_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    backup_saved: StrictBool


STUDY_TABLES = (
    "research_studies", "research_study_revisions", "participants", "messages",
    "whatsapp_imports", "whatsapp_import_entries", "participant_notes", "participant_tags",
    "workflow_artifacts", "workflow_versions", "workflow_final_reviews", "workflow_final_actions",
    "media_originals",
    "workflow_conversation_links",
)


def _study_checksum(conn: sqlite3.Connection) -> str:
    """Fingerprint all study records, excluding session and workspace settings."""
    digest = hashlib.sha256()
    for table in STUDY_TABLES:
        digest.update((table + "\n").encode())
        columns = "*" if table != "media_originals" else (
            "row_id, id, participant_id, message_id, filename, media_type, size, sha256, created_at"
        )
        for row in conn.execute(f"SELECT {columns} FROM {table} ORDER BY rowid"):
            values = [
                {"blob_sha256": hashlib.sha256(value).hexdigest(), "size": len(value)}
                if isinstance(value, bytes) else value for value in row
            ]
            digest.update(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def _key(passphrase: str, salt: bytes) -> bytes:
    """Derive a backup wrapping key from a passphrase and salt."""
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode("utf-8"))


def _schema(conn: sqlite3.Connection) -> list[tuple]:
    """Read the application-defined SQLite schema in deterministic order."""
    return conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
    ).fetchall()


def _validate_snapshot(path: Path) -> None:
    """Verify a snapshot's schema, database integrity, and stored originals."""
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA trusted_schema = OFF")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version not in (5, 6):
                raise HTTPException(422, "Backup schema is not supported by this application")
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise HTTPException(422, "Backup database integrity check failed")
            if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise HTTPException(422, "Backup database contains invalid references")
            with database.connection() as active:
                expected = [tuple(row) for row in _schema(active)
                            if version == 6 or row["tbl_name"] != "workflow_conversation_links"]
                if [tuple(row) for row in _schema(conn)] != expected:
                    raise HTTPException(422, "Backup database schema does not match this application")
            for row in conn.execute("SELECT source_bytes, source_removed, sha256 FROM whatsapp_imports"):
                if (row["source_removed"] and row["source_bytes"]) or (
                    not row["source_removed"] and hashlib.sha256(row["source_bytes"]).hexdigest() != row["sha256"]
                ):
                    raise HTTPException(422, "Backup contains a damaged WhatsApp source")
            for row in conn.execute("SELECT row_id, size, sha256 FROM media_originals"):
                media.verify_and_copy(conn, dict(row))
    except sqlite3.DatabaseError as exc:
        raise HTTPException(422, "Backup database could not be validated") from exc


def _snapshot(path: Path) -> None:
    """Create and validate a database copy without sessions or login attempts."""
    with database.connection() as source, closing(sqlite3.connect(path)) as target:
        source.backup(target)
        target.execute("PRAGMA secure_delete = ON")
        target.execute("DELETE FROM sessions")
        target.execute("DELETE FROM login_attempts")
        target.commit()
        target.execute("VACUUM")
    _validate_snapshot(path)


def _encrypt(source: BinaryIO, output: BinaryIO, passphrase: str) -> str:
    """Encrypt a snapshot with authenticated wrapping keys and return a recovery key."""
    salt, pass_nonce, recovery_nonce, nonce = os.urandom(16), os.urandom(12), os.urandom(12), os.urandom(12)
    data_key, recovery_key = os.urandom(32), os.urandom(32)
    pass_wrapped = AESGCM(_key(passphrase, salt)).encrypt(pass_nonce, data_key, MAGIC + b"passphrase")
    recovery_wrapped = AESGCM(recovery_key).encrypt(recovery_nonce, data_key, MAGIC + b"recovery")
    header = MAGIC + salt + pass_nonce + recovery_nonce + nonce + pass_wrapped + recovery_wrapped
    encryptor = Cipher(algorithms.AES(data_key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    output.write(header)
    while chunk := source.read(CHUNK_SIZE):
        output.write(encryptor.update(chunk))
    output.write(encryptor.finalize())
    output.write(encryptor.tag)
    return base64.urlsafe_b64encode(recovery_key).decode("ascii").rstrip("=")


def _decrypt(source: BinaryIO, output: BinaryIO, method: str, secret: str) -> None:
    """Authenticate and decrypt a backup using its passphrase or recovery key."""
    source.seek(0, os.SEEK_END)
    size = source.tell()
    if size < HEADER_SIZE + 16 or size - HEADER_SIZE - 16 > MAX_PLAINTEXT_BYTES:
        raise HTTPException(422, "Backup is incomplete or invalid")
    source.seek(0)
    header = source.read(HEADER_SIZE)
    if header[:8] != MAGIC:
        raise HTTPException(422, "Backup format is not supported")
    salt, pass_nonce, recovery_nonce, nonce = header[8:24], header[24:36], header[36:48], header[48:60]
    try:
        if method == "passphrase":
            data_key = AESGCM(_key(secret, salt)).decrypt(pass_nonce, header[60:108], MAGIC + b"passphrase")
        else:
            recovery_key = base64.b64decode(secret + "=", altchars=b"-_", validate=True)
            if len(recovery_key) != 32:
                raise ValueError
            data_key = AESGCM(recovery_key).decrypt(recovery_nonce, header[108:156], MAGIC + b"recovery")
        source.seek(-16, os.SEEK_END)
        tag = source.read(16)
        source.seek(HEADER_SIZE)
        decryptor = Cipher(algorithms.AES(data_key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(header)
        remaining = size - HEADER_SIZE - 16
        while remaining:
            chunk = source.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                raise HTTPException(422, "Backup is incomplete or invalid")
            remaining -= len(chunk)
            output.write(decryptor.update(chunk))
        output.write(decryptor.finalize())
    except (InvalidTag, ValueError, binascii.Error) as exc:
        raise HTTPException(422, "Backup could not be authenticated with this credential") from exc


class FileResponse(StreamingResponse):
    """Stream a temporary file and close it when the response ends."""

    def __init__(self, file: BinaryIO, headers: dict[str, str], media_type: str):
        """Create a streaming response for the given temporary file."""
        self.file = file
        super().__init__(self._chunks(), headers=headers, media_type=media_type)

    def _chunks(self):
        """Yield file contents in bounded chunks."""
        while chunk := self.file.read(CHUNK_SIZE):
            yield chunk

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Send the response and close the file even on disconnect."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.file.close()


@router.post("")
def create_backup(request: BackupRequest, user=Depends(auth.require_csrf)):
    """Create an encrypted workspace snapshot and return its recovery key."""
    file = tempfile.TemporaryFile(dir=database.data_directory(), mode="w+b")
    try:
        with tempfile.TemporaryDirectory(dir=database.data_directory(), prefix="backup-") as directory:
            path = Path(directory) / "snapshot.sqlite3"
            _snapshot(path)
            checksum = None
            if request.for_study_deletion:
                with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as snapshot:
                    if snapshot.execute("SELECT 1 FROM research_studies").fetchone() is None:
                        raise HTTPException(404, "Study not found")
                    checksum = _study_checksum(snapshot)
            if path.stat().st_size > MAX_PLAINTEXT_BYTES:
                raise HTTPException(413, "Workspace exceeds the backup format size limit")
            with path.open("rb") as source:
                recovery = _encrypt(source, file, request.passphrase)
        size = file.tell()
        file.seek(0)
        with database.connection() as conn:
            database.record_audit_event(conn, "backup_created", user["username"])
        headers = {"Content-Length": str(size), "Cache-Control": "no-store",
                   "X-Backup-Recovery-Key": recovery,
                   "Content-Disposition": 'attachment; filename="workspace.rebackup"'}
        if checksum:
            headers["X-Study-Snapshot-SHA256"] = checksum
        return FileResponse(file, headers,
                            "application/octet-stream")
    except BaseException:
        file.close()
        raise


@router.post("/delete-study")
@workspace_provider_guard
def delete_study(request: StudyDeleteRequest, user=Depends(auth.require_csrf)):
    """Delete study data after verifying confirmation and a current saved backup."""
    if not request.backup_saved:
        raise HTTPException(403, "Save and verify the complete backup before deleting the study")
    with database.connection() as conn:
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("BEGIN IMMEDIATE")
        study = conn.execute(
            "SELECT title FROM research_study_revisions ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        if study is None:
            raise HTTPException(404, "Study not found")
        if request.confirmation != study["title"]:
            raise HTTPException(422, "Confirmation does not match the current study title")
        for item in conn.execute("SELECT row_id, size, sha256 FROM media_originals"):
            media.verify_and_copy(conn, dict(item))
        if _study_checksum(conn) != request.backup_checksum:
            raise HTTPException(409, "Study data changed. Save a new backup before deleting.")
        conn.execute("DELETE FROM audit_events WHERE entity_type NOT IN ('provider', 'export') AND entity_type IS NOT NULL")
        for table in (
            "workflow_final_actions", "workflow_final_reviews", "workflow_versions",
            "workflow_artifacts", "whatsapp_import_entries", "media_originals",
            "whatsapp_imports", "participant_notes", "participant_tags", "messages",
            "participants", "research_study_revisions", "research_studies",
        ):
            conn.execute(f"DELETE FROM {table}")
        database.record_audit_event(conn, "study_permanently_deleted", user["username"])
    return {"deleted": True}


def _restore(source: BinaryIO, method: str, secret: str, actor: str) -> FileResponse:
    """Decrypt and validate a backup for isolated download without replacing live data."""
    file = tempfile.TemporaryFile(dir=database.data_directory(), mode="w+b")
    try:
        with tempfile.TemporaryDirectory(dir=database.data_directory(), prefix="restore-") as directory:
            path = Path(directory) / "snapshot.sqlite3"
            with path.open("w+b") as output:
                _decrypt(source, output, method, secret)
            _validate_snapshot(path)
            with path.open("rb") as verified:
                shutil.copyfileobj(verified, file, CHUNK_SIZE)
        size = file.tell()
        file.seek(0)
        with database.connection() as conn:
            database.record_audit_event(conn, "backup_restore_prepared", actor)
        return FileResponse(file, {"Content-Length": str(size), "Cache-Control": "no-store",
                                   "Content-Disposition": 'attachment; filename="research.sqlite3"'},
                            "application/octet-stream")
    except BaseException:
        file.close()
        raise


@router.post("/restore")
async def restore_backup(request: Request, x_backup_method: Literal["passphrase", "recovery"] = Header(),
                         x_backup_secret: str = Header(max_length=2800), user=Depends(auth.require_csrf)):
    """Stage an uploaded backup and prepare a verified recovery database."""
    try:
        secret = base64.b64decode(x_backup_secret, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeError) as exc:
        raise HTTPException(422, "Invalid backup credential") from exc
    if not secret or len(secret) > 512:
        raise HTTPException(422, "Invalid backup credential")
    with tempfile.TemporaryFile(dir=database.data_directory(), mode="w+b") as file:
        async for chunk in request.stream():
            await run_in_threadpool(file.write, chunk)
        file.seek(0)
        return await run_in_threadpool(_restore, file, x_backup_method, secret, user["username"])
