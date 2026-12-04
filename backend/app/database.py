import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


def data_directory() -> Path:
    """Resolve the configured data directory or the platform-specific default."""
    configured = os.environ.get("RESEARCH_ETHNOGRAPHY_DATA_DIR")
    if configured:
        return Path(configured).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "RemoteEthnography"
    return Path.home() / ".local" / "share" / "remote-ethnography"


def database_path() -> Path:
    """Return the SQLite database path inside the data directory."""
    return data_directory() / "research.sqlite3"


def current_time() -> float:
    """Return the current UTC time as a Unix timestamp."""
    return datetime.now(timezone.utc).timestamp()


def current_timestamp() -> str:
    """Return the current UTC time as an ISO-formatted timestamp."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Open a transactional SQLite connection with foreign keys enabled."""
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        os.chmod(path.parent, 0o700)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()
    if os.name == "posix" and path.exists():
        os.chmod(path, 0o600)


def initialize_database() -> None:
    """Create the core schema and reject unsupported newer database versions."""
    with connection() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > 6:
            raise RuntimeError(f"Database schema version {version} is newer than this application")
        conn.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS researcher (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                username TEXT NOT NULL UNIQUE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash BLOB PRIMARY KEY,
                created_at REAL NOT NULL,
                last_activity REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS login_attempts (
                client_key BLOB PRIMARY KEY,
                failures INTEGER NOT NULL,
                window_started REAL NOT NULL,
                blocked_until REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS participants (
                id TEXT PRIMARY KEY,
                pseudonym TEXT,
                preferred_language TEXT NOT NULL CHECK (preferred_language IN ('fr', 'en')),
                consent_status TEXT NOT NULL CHECK (
                    consent_status IN ('unknown', 'obtained', 'not_obtained', 'withdrawn')
                ),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                participant_id TEXT NOT NULL REFERENCES participants(id),
                sender TEXT NOT NULL CHECK (sender IN ('participant', 'researcher')),
                original_text TEXT NOT NULL,
                source_timestamp TEXT,
                entry_method TEXT NOT NULL CHECK (entry_method = 'manual'),
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS messages_participant_idx
                ON messages(participant_id, created_at);
            CREATE TABLE IF NOT EXISTS whatsapp_imports (
                id TEXT PRIMARY KEY,
                participant_id TEXT NOT NULL REFERENCES participants(id),
                filename TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                source_bytes BLOB NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('review_required', 'confirmed')),
                warnings TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(participant_id, sha256)
            );
            CREATE TABLE IF NOT EXISTS whatsapp_import_entries (
                id TEXT PRIMARY KEY,
                import_id TEXT NOT NULL REFERENCES whatsapp_imports(id),
                sequence INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('message', 'system')),
                sender_label TEXT,
                source_timestamp TEXT,
                original_text TEXT NOT NULL,
                sender TEXT CHECK (sender IN ('participant', 'researcher', 'system')),
                UNIQUE(import_id, sequence)
            );
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                actor TEXT,
                entity_type TEXT,
                entity_id TEXT
            );
            """
        )
        audit_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(audit_events)")
        }
        if "entity_type" not in audit_columns:
            conn.execute("ALTER TABLE audit_events ADD COLUMN entity_type TEXT")
        if "entity_id" not in audit_columns:
            conn.execute("ALTER TABLE audit_events ADD COLUMN entity_id TEXT")
        if version < 1:
            conn.execute("PRAGMA user_version = 1")


def record_audit_event(
    conn: sqlite3.Connection,
    event_type: str,
    actor: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> None:
    """Record a content-free audit event in the caller's transaction."""
    conn.execute(
        """INSERT INTO audit_events
           (event_type, occurred_at, actor, entity_type, entity_id)
           VALUES (?, ?, ?, ?, ?)""",
        (event_type, current_timestamp(), actor, entity_type, entity_id),
    )
