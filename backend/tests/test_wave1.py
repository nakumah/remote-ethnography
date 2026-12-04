import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import database
from app.auth import SESSION_COOKIE
from app.main import app


LOCAL_HEADERS = {"Origin": "http://localhost"}
PASSWORD = "synthetic-password-123"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated local application client with default session timeouts."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS", raising=False)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as test_client:
        yield test_client


def setup_account(client: TestClient) -> tuple[str, str]:
    """Set up a synthetic account, verify its cookie, and return CSRF and session tokens."""
    result = client.post(
        "/api/auth/setup",
        json={"username": "researcher", "password": PASSWORD},
        headers=LOCAL_HEADERS,
    )
    assert result.status_code == 201
    cookie_header = result.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=strict" in cookie_header
    expected_max_age = os.environ.get("RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS", "2592000")
    assert f"max-age={expected_max_age}" in cookie_header
    assert "secure" not in cookie_header
    return result.json()["csrf_token"], client.cookies[SESSION_COOKIE]


def test_one_time_setup_login_rotation_and_failure(client: TestClient):
    """Enforce one-time setup and rotate the session on successful login."""
    assert client.get("/api/auth/status").json() == {"setup_required": True}
    csrf, original_cookie = setup_account(client)
    assert client.get("/api/auth/status").json() == {"setup_required": False}
    assert client.get("/api/auth/session").json() == {
        "authenticated": True,
        "user": {"username": "researcher"},
        "csrf_token": csrf,
    }

    second = client.post(
        "/api/auth/setup",
        json={"username": "another", "password": PASSWORD},
        headers=LOCAL_HEADERS,
    )
    assert second.status_code == 409

    failed = client.post(
        "/api/auth/login",
        json={"username": "researcher", "password": "wrong-password-123"},
        headers=LOCAL_HEADERS,
    )
    assert failed.status_code == 401
    assert "wrong-password" not in failed.text

    logged_in = client.post(
        "/api/auth/login",
        json={"username": "researcher", "password": PASSWORD},
        headers=LOCAL_HEADERS,
    )
    assert logged_in.status_code == 200
    assert client.cookies[SESSION_COOKIE] != original_cookie
    assert client.get("/api/auth/session").status_code == 200
    with TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12346),
    ) as stale_client:
        old_session = stale_client.get(
            "/api/auth/session",
            headers={"Cookie": f"{SESSION_COOKIE}={original_cookie}"},
        )
    assert old_session.status_code == 401


def test_session_csrf_logout_and_local_origin(client: TestClient):
    """Require CSRF and a local origin for writes and invalidate logout sessions."""
    setup_account(client)
    no_token = client.post("/api/auth/logout", headers=LOCAL_HEADERS)
    assert no_token.status_code == 403

    session = client.get("/api/auth/session").json()
    no_origin = client.post(
        "/api/participants",
        json={},
        headers={"X-CSRF-Token": session["csrf_token"]},
    )
    assert no_origin.status_code == 403
    cross_origin = client.post(
        "/api/participants",
        json={},
        headers={
            "Origin": "https://evil.example",
            "X-CSRF-Token": session["csrf_token"],
        },
    )
    assert cross_origin.status_code == 403

    logout = client.post(
        "/api/auth/logout",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": session["csrf_token"]},
    )
    assert logout.status_code == 204
    assert client.get("/api/auth/session").status_code == 401


def test_non_loopback_client_is_rejected(client: TestClient):
    """Reject requests from a non-loopback client."""
    with TestClient(app, base_url="http://localhost", client=("192.0.2.20", 12345)) as remote_client:
        response = remote_client.get("/api/auth/status", headers={"Host": "localhost"})
    assert response.status_code == 403


def test_vite_dev_origin_is_allowed_but_unconfigured_port_is_rejected(
    client: TestClient,
):
    """Allow the configured development origin but reject another port."""
    response = client.post(
        "/api/auth/setup",
        json={"username": "researcher", "password": PASSWORD},
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert response.status_code == 201
    csrf = response.json()["csrf_token"]
    rejected = client.post(
        "/api/participants",
        json={},
        headers={
            "Origin": "http://127.0.0.1:5174",
            "X-CSRF-Token": csrf,
        },
    )
    assert rejected.status_code == 403


def test_https_session_cookie_is_secure(client: TestClient):
    """Set the secure cookie flag for an HTTPS login."""
    setup_account(client)
    with TestClient(
        app,
        base_url="https://localhost",
        client=("127.0.0.1", 12347),
    ) as https_client:
        response = https_client.post(
            "/api/auth/login",
            json={"username": "researcher", "password": PASSWORD},
            headers={"Origin": "https://localhost"},
        )
    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


def test_idle_and_max_session_expiration_with_clock(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """Expire sessions at their maximum age and after the idle timeout."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS", "15")
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS", "30")
    clock = [1_000.0]
    monkeypatch.setattr(database, "current_time", lambda: clock[0])
    setup_account(client)
    clock[0] = 1_014.0
    assert client.get("/api/auth/session").status_code == 200
    clock[0] = 1_030.0
    assert client.get("/api/auth/session").status_code == 401

    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS", "15")
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS", "100")
    clock[0] = 2_000.0
    login = client.post(
        "/api/auth/login",
        json={"username": "researcher", "password": PASSWORD},
        headers=LOCAL_HEADERS,
    )
    assert login.status_code == 200
    clock[0] = 2_016.0
    assert client.get("/api/auth/session").status_code == 401


def test_participants_messages_audit_and_immutable_api_shape(client: TestClient):
    """Preserve original messages and audit actions without exposing text or passwords."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    invalid_csrf = client.post(
        "/api/participants",
        json={},
        headers={**LOCAL_HEADERS, "X-CSRF-Token": "not-the-session-token"},
    )
    assert invalid_csrf.status_code == 403
    response = client.post(
        "/api/participants",
        json={
            "pseudonym": "synthetic-person",
            "preferred_language": "fr",
            "consent_status": "obtained",
        },
        headers=headers,
    )
    assert response.status_code == 201
    participant = response.json()
    assert participant["id"]
    assert participant["pseudonym"] == "synthetic-person"
    assert client.get("/api/participants").json() == [participant]
    assert client.get(f"/api/participants/{participant['id']}").json() == participant

    original_text = "  Bonjour,\nsynthetic message.  "
    created = client.post(
        f"/api/participants/{participant['id']}/messages",
        json={
            "sender": "participant",
            "original_text": original_text,
            "source_timestamp": "2025-11-15T09:30",
        },
        headers=headers,
    )
    assert created.status_code == 201
    message = created.json()
    assert message["original_text"] == original_text
    assert message["source_timestamp"] == "2025-11-15T09:30"
    assert message["entry_method"] == "manual"
    assert client.get(f"/api/participants/{participant['id']}/messages").json() == [message]
    assert client.put(f"/api/participants/{participant['id']}/messages/{message['id']}").status_code == 404
    assert client.delete(f"/api/participants/{participant['id']}/messages/{message['id']}").status_code == 404

    with database.connection() as conn:
        events = [row["event_type"] for row in conn.execute("SELECT event_type FROM audit_events")]
        participant_event = conn.execute(
            """SELECT actor, entity_type, entity_id FROM audit_events
               WHERE event_type = 'participant_created'"""
        ).fetchone()
        message_event = conn.execute(
            """SELECT actor, entity_type, entity_id FROM audit_events
               WHERE event_type = 'message_created'"""
        ).fetchone()
        serialized_audit = " ".join(
            str(value)
            for row in conn.execute("SELECT event_type, actor, occurred_at FROM audit_events")
            for value in row
        )
        stored_password = conn.execute(
            "SELECT password_hash FROM researcher WHERE id = 1"
        ).fetchone()["password_hash"]
    assert {"account_setup", "participant_created", "message_created"} <= set(events)
    assert tuple(participant_event) == ("researcher", "participant", participant["id"])
    assert tuple(message_event) == ("researcher", "message", message["id"])
    assert original_text not in serialized_audit
    assert PASSWORD not in serialized_audit
    assert PASSWORD.encode() not in stored_password


def test_participant_profile_update_is_atomic_audited_and_preserves_messages(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """Roll back profile updates on audit failure and preserve messages on success."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    participant = client.post("/api/participants", headers=headers, json={
        "pseudonym": "synthetic", "preferred_language": "fr", "consent_status": "obtained",
    }).json()
    message = client.post(f"/api/participants/{participant['id']}/messages", headers=headers, json={
        "sender": "participant", "original_text": "synthetic original",
    }).json()
    url = f"/api/participants/{participant['id']}"
    update = {"pseudonym": "new synthetic", "preferred_language": "en", "consent_status": "withdrawn"}
    assert client.patch(url, headers=LOCAL_HEADERS, json=update).status_code == 403
    assert client.patch(url, headers=headers, json={**update, "preferred_language": "invalid"}).status_code == 422
    assert client.get(url).json() == participant
    record_audit = database.record_audit_event

    def fail_consent_audit(conn, event_type, *args):
        """Simulate a consent audit failure while recording other events normally."""
        if event_type.startswith("participant_consent_changed:"):
            raise sqlite3.OperationalError("synthetic audit failure")
        return record_audit(conn, event_type, *args)

    with monkeypatch.context() as patch:
        patch.setattr(database, "record_audit_event", fail_consent_audit)
        with pytest.raises(sqlite3.OperationalError, match="synthetic audit failure"):
            client.patch(url, headers=headers, json=update)
    assert client.get(url).json() == participant
    with database.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_events WHERE event_type = 'participant_updated'").fetchone()[0] == 0
    response = client.patch(url, headers=headers, json=update)
    assert response.status_code == 200
    assert response.json() == {**participant, **update}
    assert client.get(f"{url}/messages").json() == [message]
    with database.connection() as conn:
        events = [row["event_type"] for row in conn.execute("SELECT event_type FROM audit_events")]
    assert "participant_updated" in events
    assert "participant_consent_changed:obtained->withdrawn" in events
    assert "new synthetic" not in repr(events)
    assert client.patch("/api/participants/missing", headers=headers, json=update).status_code == 404


def test_data_directory_isolation(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Initialize an independent database when the data directory changes."""
    setup_account(client)
    original_dir = Path(database.database_path()).parent
    isolated = tmp_path / "isolated"
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(isolated))
    database.initialize_database()
    assert database.database_path().parent == isolated
    with database.connection() as conn:
        assert conn.execute("SELECT 1 FROM researcher").fetchone() is None
    assert (original_dir / "research.sqlite3").exists()


def test_audit_schema_additive_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Add entity columns to an existing audit schema."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "legacy-data"))
    path = database.database_path()
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as conn:
        conn.execute(
            """CREATE TABLE audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                actor TEXT
            )"""
        )
    database.initialize_database()
    with database.connection() as conn:
        columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(audit_events)")
        }
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    assert {"entity_type", "entity_id"} <= columns
    assert version == 1


def test_newer_database_schema_is_not_downgraded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Reject a database with a future schema version without changing it."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "future-data"))
    path = database.database_path()
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA user_version = 999")
    with pytest.raises(RuntimeError, match="newer than this application"):
        database.initialize_database()
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 999


def test_provider_settings_require_authentication(client: TestClient):
    """Reject anonymous participant and provider-settings reads."""
    assert client.get("/api/participants").status_code == 401
    assert client.get("/api/provider-settings/deepl").status_code == 401
    assert client.get("/api/provider-settings/openai").status_code == 401
