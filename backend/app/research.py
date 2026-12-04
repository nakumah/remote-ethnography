import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from . import auth, database

router = APIRouter()

_STUDY_FIELDS = (
    "title",
    "research_question",
    "description",
    "goals",
    "topics_to_explore",
    "topics_to_avoid",
    "desired_tone",
)


class StudyUpdate(BaseModel):
    """Fields used to create a new immutable study revision."""
    title: str = Field(max_length=500)
    research_question: str = Field(max_length=10_000)
    description: str = Field(max_length=10_000)
    goals: str = Field(max_length=10_000)
    topics_to_explore: str = Field(max_length=10_000)
    topics_to_avoid: str = Field(max_length=10_000)
    desired_tone: str = Field(max_length=10_000)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        """Reject a study title containing only whitespace."""
        if not value.strip():
            raise ValueError("title must not be blank")
        return value


class NoteCreate(BaseModel):
    """A participant note and its optional related message ID."""
    text: str = Field(min_length=1, max_length=100_000)
    message_id: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        """Reject notes containing only whitespace."""
        if not value.strip():
            raise ValueError("text must not be blank")
        return value


class TagCreate(BaseModel):
    """A participant tag name to validate and save."""
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        """Reject blank tag names and remove surrounding whitespace."""
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


def initialize_research_tables() -> None:
    """Apply the study, note, and tag schema migration when required."""
    with database.connection() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version in (2, 3, 4, 5, 6):
            return
        if version != 1:
            raise RuntimeError(f"Cannot apply research migration to schema version {version}")
        conn.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS research_studies (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                id TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS research_study_revisions (
                revision_id TEXT PRIMARY KEY,
                study_id TEXT NOT NULL REFERENCES research_studies(id),
                revision INTEGER NOT NULL CHECK (revision > 0),
                title TEXT NOT NULL,
                research_question TEXT NOT NULL,
                description TEXT NOT NULL,
                goals TEXT NOT NULL,
                topics_to_explore TEXT NOT NULL,
                topics_to_avoid TEXT NOT NULL,
                desired_tone TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(study_id, revision)
            );
            CREATE TRIGGER IF NOT EXISTS research_study_revisions_no_update
            BEFORE UPDATE ON research_study_revisions
            BEGIN
                SELECT RAISE(ABORT, 'study revisions are immutable');
            END;
            CREATE TABLE IF NOT EXISTS participant_notes (
                id TEXT PRIMARY KEY,
                participant_id TEXT NOT NULL REFERENCES participants(id),
                message_id TEXT,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS participant_notes_order_idx
                ON participant_notes(participant_id, created_at, id);
            CREATE TABLE IF NOT EXISTS participant_tags (
                id TEXT PRIMARY KEY,
                participant_id TEXT NOT NULL REFERENCES participants(id),
                name TEXT NOT NULL,
                name_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(participant_id, name_key)
            );
            CREATE INDEX IF NOT EXISTS participant_tags_order_idx
                ON participant_tags(participant_id, created_at, id);
            """
        )
        conn.execute("PRAGMA user_version = 2")


def _study_record(conn: sqlite3.Connection) -> dict[str, object] | None:
    """Return the study and its latest revision, or None when no study exists."""
    study = conn.execute(
        "SELECT id, created_at FROM research_studies WHERE singleton = 1"
    ).fetchone()
    if study is None:
        return None
    revision = conn.execute(
        """SELECT revision_id, revision, title, research_question, description,
                  goals, topics_to_explore, topics_to_avoid, desired_tone, created_at
           FROM research_study_revisions
           WHERE study_id = ? ORDER BY revision DESC LIMIT 1""",
        (study["id"],),
    ).fetchone()
    if revision is None:
        raise RuntimeError("Study exists without a revision")
    result: dict[str, object] = {
        "id": study["id"],
        "revision_id": revision["revision_id"],
        "revision": revision["revision"],
        "created_at": study["created_at"],
        "updated_at": revision["created_at"],
    }
    result.update({field: revision[field] for field in _STUDY_FIELDS})
    return result


@router.get("/study")
def get_study(
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object] | None:
    """Return the current study revision to an authenticated user."""
    with database.connection() as conn:
        return _study_record(conn)


@router.put("/study")
def save_study(
    study: StudyUpdate,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Create the study if needed and append an immutable revision."""
    values = study.model_dump()
    with database.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute(
            "SELECT id, created_at FROM research_studies WHERE singleton = 1"
        ).fetchone()
        if current is None:
            study_id = str(uuid.uuid4())
            created_at = database.current_timestamp()
            conn.execute(
                "INSERT INTO research_studies (singleton, id, created_at) VALUES (1, ?, ?)",
                (study_id, created_at),
            )
        else:
            study_id = current["id"]
            created_at = current["created_at"]
        row = conn.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 AS next_revision "
            "FROM research_study_revisions WHERE study_id = ?",
            (study_id,),
        ).fetchone()
        revision_number = row["next_revision"]
        revision_id = str(uuid.uuid4())
        updated_at = database.current_timestamp()
        conn.execute(
            """INSERT INTO research_study_revisions
               (revision_id, study_id, revision, title, research_question,
                description, goals, topics_to_explore, topics_to_avoid,
                desired_tone, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                revision_id,
                study_id,
                revision_number,
                *(values[field] for field in _STUDY_FIELDS),
                updated_at,
            ),
        )
        database.record_audit_event(
            conn, "study_revision_created", user["username"], "study", study_id
        )
        result = _study_record(conn)
    if result is None:
        raise HTTPException(status_code=500, detail="Unable to save study")
    return result


def _require_participant(conn: sqlite3.Connection, participant_id: str) -> None:
    """Raise 404 when the participant does not exist in the current transaction."""
    if conn.execute(
        "SELECT 1 FROM participants WHERE id = ?", (participant_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="Participant not found")


def _note_rows(conn: sqlite3.Connection, participant_id: str, note_id: str | None = None):
    """Fetch participant notes with previews of available, owned linked messages."""
    return conn.execute(
        """SELECT n.id, n.participant_id, n.message_id, n.text, n.created_at,
                  substr(COALESCE(m.original_text, e.original_text), 1, 151) AS message_preview
           FROM participant_notes n
           LEFT JOIN messages m ON m.id = n.message_id AND m.participant_id = n.participant_id
           LEFT JOIN whatsapp_import_entries e ON e.id = n.message_id
               AND e.kind = 'message' AND e.sender IN ('participant', 'researcher')
               AND EXISTS (SELECT 1 FROM whatsapp_imports i
                           WHERE i.id = e.import_id AND i.participant_id = n.participant_id
                             AND i.status = 'confirmed')
           WHERE n.participant_id = ? AND (? IS NULL OR n.id = ?)
           ORDER BY n.created_at, n.id""",
        (participant_id, note_id, note_id),
    ).fetchall()


@router.get("/participants/{participant_id}/notes")
def list_notes(
    participant_id: str,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> list[dict[str, object]]:
    """List a participant's notes in recorded order."""
    with database.connection() as conn:
        _require_participant(conn, participant_id)
        rows = _note_rows(conn, participant_id)
    return [dict(row) for row in rows]


@router.post(
    "/participants/{participant_id}/notes", status_code=status.HTTP_201_CREATED
)
def create_note(
    participant_id: str,
    note: NoteCreate,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Create a note after validating ownership of any linked message."""
    note_id = str(uuid.uuid4())
    created_at = database.current_timestamp()
    with database.connection() as conn:
        _require_participant(conn, participant_id)
        if note.message_id is not None:
            owned_manual = conn.execute(
                "SELECT 1 FROM messages WHERE id = ? AND participant_id = ?",
                (note.message_id, participant_id),
            ).fetchone()
            owned_imported = conn.execute(
                """SELECT 1 FROM whatsapp_import_entries e
                   JOIN whatsapp_imports i ON i.id = e.import_id
                   WHERE e.id = ? AND i.participant_id = ?
                     AND i.status = 'confirmed' AND e.kind = 'message'
                     AND e.sender IN ('participant', 'researcher')""",
                (note.message_id, participant_id),
            ).fetchone()
            if owned_manual is None and owned_imported is None:
                raise HTTPException(
                    status_code=422,
                    detail="Message must belong to this participant and be available",
                )
        conn.execute(
            """INSERT INTO participant_notes
               (id, participant_id, message_id, text, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (note_id, participant_id, note.message_id, note.text, created_at),
        )
        database.record_audit_event(
            conn, "participant_note_created", user["username"], "note", note_id
        )
        row = _note_rows(conn, participant_id, note_id)[0]
    return dict(row)


@router.get("/participants/{participant_id}/tags")
def list_tags(
    participant_id: str,
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> list[dict[str, object]]:
    """List the tags belonging to an existing participant."""
    with database.connection() as conn:
        _require_participant(conn, participant_id)
        rows = conn.execute(
            """SELECT id, participant_id, name, created_at
               FROM participant_tags WHERE participant_id = ?
               ORDER BY created_at, id""",
            (participant_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post(
    "/participants/{participant_id}/tags", status_code=status.HTTP_201_CREATED
)
def create_tag(
    participant_id: str,
    tag: TagCreate,
    user: dict[str, str] = Depends(auth.require_csrf),
) -> dict[str, object]:
    """Create a participant tag, rejecting case-insensitive duplicates."""
    tag_id = str(uuid.uuid4())
    created_at = database.current_timestamp()
    name_key = tag.name.casefold()
    try:
        with database.connection() as conn:
            _require_participant(conn, participant_id)
            conn.execute(
                """INSERT INTO participant_tags
                   (id, participant_id, name, name_key, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (tag_id, participant_id, tag.name, name_key, created_at),
            )
            database.record_audit_event(
                conn, "participant_tag_created", user["username"], "tag", tag_id
            )
            row = conn.execute(
                """SELECT id, participant_id, name, created_at
                   FROM participant_tags WHERE id = ?""",
                (tag_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        with database.connection() as conn:
            existing_tag = conn.execute(
                "SELECT 1 FROM participant_tags WHERE participant_id = ? AND name_key = ?",
                (participant_id, name_key),
            ).fetchone()
        if existing_tag is not None:
            raise HTTPException(status_code=409, detail="Tag already exists") from exc
        raise
    return dict(row)
