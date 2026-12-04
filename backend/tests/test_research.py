import base64
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import conversation_deletion, database, media, research, workflows
from app.auth import SESSION_COOKIE, router as auth_router
from app.imports import router as imports_router
from app.participants import router as participants_router

HEADERS = {"Origin": "http://localhost"}
PASSWORD = "synthetic-password-123"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated local test client with research routes and migrations."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "synthetic-data"))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        """Initialize the test database schemas when the app starts."""
        database.initialize_database()
        research.initialize_research_tables()
        workflows.initialize_workflow_tables()
        media.initialize_media_tables()
        conversation_deletion.initialize_deletion_schema()
        workflows.initialize_conversation_link_schema()
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(participants_router, prefix="/api/participants")
    app.include_router(imports_router, prefix="/api/imports")
    app.include_router(research.router, prefix="/api")
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as test_client:
        yield test_client


def setup_account(client: TestClient) -> str:
    """Set up a synthetic account and return its CSRF token."""
    response = client.post(
        "/api/auth/setup",
        headers=HEADERS,
        json={"username": "researcher", "password": PASSWORD},
    )
    assert response.status_code == 201
    assert client.cookies[SESSION_COOKIE]
    return response.json()["csrf_token"]


def create_participant(client: TestClient, csrf: str) -> str:
    """Create a participant with obtained consent and return its ID."""
    response = client.post(
        "/api/participants",
        headers={**HEADERS, "X-CSRF-Token": csrf},
        json={"pseudonym": "synthetic-person", "consent_status": "obtained"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_study_is_empty_then_saves_immutable_revisions(client: TestClient):
    """Create successive study revisions and enforce revision immutability."""
    csrf = setup_account(client)
    assert client.get("/api/study").status_code == 200
    assert client.get("/api/study").json() is None

    payload = {
        "title": "Synthetic study",
        "research_question": "How do synthetic participants describe routines?",
        "description": "Synthetic-only description",
        "goals": "Understand routines",
        "topics_to_explore": "Daily practices",
        "topics_to_avoid": "Private identifiers",
        "desired_tone": "Respectful",
    }
    headers = {**HEADERS, "X-CSRF-Token": csrf}
    first = client.put("/api/study", headers=headers, json=payload)
    assert first.status_code == 200
    revision_one = first.json()
    assert revision_one["revision"] == 1
    assert revision_one["revision_id"]
    assert revision_one["id"]
    assert revision_one["created_at"] <= revision_one["updated_at"]

    payload["title"] = "Updated synthetic study"
    second = client.put("/api/study", headers=headers, json=payload)
    assert second.status_code == 200
    revision_two = second.json()
    assert revision_two["revision"] == 2
    assert revision_two["id"] == revision_one["id"]
    assert revision_two["revision_id"] != revision_one["revision_id"]
    with database.connection() as conn:
        revisions = conn.execute(
            """SELECT revision, title FROM research_study_revisions
               WHERE study_id = ? ORDER BY revision""",
            (revision_one["id"],),
        ).fetchall()
    assert [tuple(row) for row in revisions] == [
        (1, "Synthetic study"),
        (2, "Updated synthetic study"),
    ]
    research.initialize_research_tables()
    with database.connection() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM research_study_revisions"
        ).fetchone()[0] == 2
    with pytest.raises(sqlite3.IntegrityError):
        with database.connection() as conn:
            conn.execute(
                "UPDATE research_study_revisions SET title = 'overwritten' WHERE revision = 1"
            )
    assert client.get("/api/study").json() == revision_two
    assert client.put(
        "/api/study",
        headers=headers,
        json={**payload, "title": "   "},
    ).status_code == 422


def test_research_migration_preserves_existing_participant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Preserve existing participants when the research migration runs repeatedly."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "existing-data"))
    database.initialize_database()
    with database.connection() as conn:
        conn.execute(
            """INSERT INTO participants
               (id, pseudonym, preferred_language, consent_status, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            ("existing", "synthetic", "fr", "unknown", "2026-01-01"),
        )
    research.initialize_research_tables()
    database.initialize_database()
    research.initialize_research_tables()
    with database.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert conn.execute(
            "SELECT pseudonym FROM participants WHERE id = 'existing'"
        ).fetchone()[0] == "synthetic"


def test_notes_validate_ownership_and_include_confirmed_import_messages(client: TestClient):
    """Allow notes on owned manual or confirmed imported messages, not other records."""
    csrf = setup_account(client)
    participant_id = create_participant(client, csrf)
    other_id = create_participant(client, csrf)
    write_headers = {**HEADERS, "X-CSRF-Token": csrf}

    manual = client.post(
        f"/api/participants/{participant_id}/messages",
        headers=write_headers,
        json={"sender": "participant", "original_text": "synthetic manual message"},
    ).json()
    note = client.post(
        f"/api/participants/{participant_id}/notes",
        headers=write_headers,
        json={"text": "synthetic note", "message_id": manual["id"]},
    )
    assert note.status_code == 201
    assert note.json()["message_id"] == manual["id"]
    assert note.json()["message_preview"] == "synthetic manual message"
    assert client.get(f"/api/participants/{participant_id}/notes").json() == [note.json()]
    assert client.post(
        f"/api/participants/{other_id}/notes",
        headers=write_headers,
        json={"text": "synthetic wrong-owner note", "message_id": manual["id"]},
    ).status_code == 422

    source = b"[11/4/26, 12:44 PM] Participant: Synthetic imported message\n"
    uploaded = client.post(
        "/api/imports/whatsapp-text",
        headers=write_headers,
        json={
            "participant_id": participant_id,
            "filename": "synthetic.txt",
            "content_base64": base64.b64encode(source).decode("ascii"),
        },
    )
    assert uploaded.status_code == 201
    imported = uploaded.json()
    confirmed = client.post(
        f"/api/imports/{imported['id']}/confirm",
        headers=write_headers,
        json={"sender_mapping": {"Participant": "participant"}},
    )
    assert confirmed.status_code == 200
    imported_message_id = confirmed.json()["entries"][0]["sequence"]
    with database.connection() as conn:
        imported_message = conn.execute(
            "SELECT id FROM whatsapp_import_entries WHERE import_id = ?",
            (imported["id"],),
        ).fetchone()["id"]
    assert imported_message_id == 0
    imported_note = client.post(
        f"/api/participants/{participant_id}/notes",
        headers=write_headers,
        json={"text": "synthetic import note", "message_id": imported_message},
    )
    assert imported_note.status_code == 201
    assert imported_note.json()["message_id"] == imported_message
    assert imported_note.json()["message_preview"] == "Synthetic imported message"
    assert [item["message_preview"] for item in client.get(f"/api/participants/{participant_id}/notes").json()] == [
        "synthetic manual message", "Synthetic imported message",
    ]
    assert client.post(
        f"/api/participants/{participant_id}/notes",
        headers=write_headers,
        json={"text": "synthetic unconfirmed note", "message_id": "not-a-message"},
    ).status_code == 422
    assert client.get("/api/participants/unknown/notes").status_code == 404


def test_note_message_preview_is_bounded_and_optional(client: TestClient):
    """Limit linked message previews and omit them for unlinked notes."""
    csrf = setup_account(client)
    participant_id = create_participant(client, csrf)
    headers = {**HEADERS, "X-CSRF-Token": csrf}
    message = client.post(
        f"/api/participants/{participant_id}/messages", headers=headers,
        json={"sender": "participant", "original_text": "x" * 200},
    ).json()
    linked = client.post(
        f"/api/participants/{participant_id}/notes", headers=headers,
        json={"text": "linked note", "message_id": message["id"]},
    ).json()
    unlinked = client.post(
        f"/api/participants/{participant_id}/notes", headers=headers,
        json={"text": "participant note"},
    ).json()
    assert linked["message_preview"] == "x" * 151
    assert unlinked["message_preview"] is None


def test_tags_conflict_case_insensitively_and_auth_csrf_are_required(client: TestClient):
    """Enforce authorization and case-insensitive uniqueness of participant tags."""
    assert client.get("/api/study").status_code == 401
    csrf = setup_account(client)
    participant_id = create_participant(client, csrf)
    endpoint = f"/api/participants/{participant_id}/tags"
    assert client.post(endpoint, json={"name": "Sensitive"}).status_code == 403
    headers = {**HEADERS, "X-CSRF-Token": csrf}
    created = client.post(endpoint, headers=headers, json={"name": "Daily Routine"})
    assert created.status_code == 201
    assert created.json()["name"] == "Daily Routine"
    duplicate = client.post(endpoint, headers=headers, json={"name": "daily routine"})
    assert duplicate.status_code == 409
    assert client.get(endpoint).json() == [created.json()]
    assert client.get("/api/participants/missing/tags").status_code == 404


def test_withdrawal_retains_content_and_audits_without_text(client: TestClient):
    """Retain existing research content on withdrawal without auditing its text."""
    csrf = setup_account(client)
    participant_id = create_participant(client, csrf)
    headers = {**HEADERS, "X-CSRF-Token": csrf}
    original_text = "synthetic original message"
    message = client.post(
        f"/api/participants/{participant_id}/messages",
        headers=headers,
        json={"sender": "participant", "original_text": original_text},
    ).json()
    client.post(
        f"/api/participants/{participant_id}/notes",
        headers=headers,
        json={"text": "synthetic private note", "message_id": message["id"]},
    )

    response = client.patch(
        f"/api/participants/{participant_id}/consent",
        headers=headers,
        json={"consent_status": "withdrawn"},
    )
    assert response.status_code == 200
    assert response.json()["consent_status"] == "withdrawn"
    assert client.patch(
        f"/api/participants/{participant_id}/consent",
        headers=headers,
        json={"consent_status": "invalid"},
    ).status_code == 422
    assert client.get(f"/api/participants/{participant_id}/messages").json()[0][
        "original_text"
    ] == original_text
    assert len(client.get(f"/api/participants/{participant_id}/notes").json()) == 1

    with database.connection() as conn:
        event = conn.execute(
            """SELECT event_type, actor, entity_type, entity_id
               FROM audit_events WHERE event_type LIKE 'participant_consent_changed:%'"""
        ).fetchone()
        audit_text = " ".join(
            str(value)
            for row in conn.execute(
                "SELECT event_type, actor, entity_type, entity_id FROM audit_events"
            )
            for value in row
        )
    assert tuple(event) == (
        "participant_consent_changed:obtained->withdrawn",
        "researcher",
        "participant",
        participant_id,
    )
    assert original_text not in audit_text
    assert "synthetic private note" not in audit_text
