import base64
import hashlib
import sqlite3

from fastapi.testclient import TestClient

from app import backups, database
from app.main import app
from test_wave1 import client, setup_account
from test_workflows import enable, env, setup


def restore(client, headers, backup, method, secret):
    """Submit encrypted backup bytes with an encoded recovery credential."""
    return client.post("/api/backups/restore", content=backup, headers={
        **headers, "X-Backup-Method": method,
        "X-Backup-Secret": base64.b64encode(secret.encode()).decode(),
    })


def test_backup_restores_with_passphrase_or_unique_recovery_key(client, tmp_path, monkeypatch):
    """Recover originals with either credential without replacing the active workspace."""
    csrf, _ = setup_account(client)
    headers = {"Origin": "http://localhost", "X-CSRF-Token": csrf}
    participant = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic"}).json()["id"]
    message = client.post(f"/api/participants/{participant}/messages", headers=headers, json={
        "sender": "participant", "original_text": "synthetic private original",
    }).json()["id"]
    original = b"synthetic media bytes"
    assert client.post(f"/api/participants/{participant}/media", headers={
        **headers, "X-Media-Filename": "sample.mp3", "X-Media-Type": "audio/mpeg",
        "X-Media-Message-Id": message,
    }, content=original).status_code == 201
    source = b"[11/4/26, 12:44 PM] Participant: synthetic imported message\n"
    imported = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt", "content_base64": base64.b64encode(source).decode(),
    }).json()
    assert client.post(f"/api/imports/{imported['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"Participant": "participant"}}).status_code == 200
    response = client.post("/api/backups", headers=headers, json={"passphrase": "synthetic passphrase"})
    assert response.status_code == 200
    data = response.content
    key = response.headers["X-Backup-Recovery-Key"]
    assert b"synthetic private original" not in data and key.encode() not in data
    second = client.post("/api/backups", headers=headers, json={"passphrase": "different passphrase"})
    assert second.headers["X-Backup-Recovery-Key"] != key
    for method, secret in (("passphrase", "synthetic passphrase"), ("recovery", key)):
        result = restore(client, headers, data, method, secret)
        assert result.status_code == 200
        path = tmp_path / f"{method}.sqlite3"
        path.write_bytes(result.content)
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT original_text FROM messages WHERE id = ?", (message,)).fetchone()[0] == "synthetic private original"
            assert conn.execute("SELECT data FROM media_originals WHERE message_id = ?", (message,)).fetchone()[0] == original
            row = conn.execute("SELECT source_bytes, sha256 FROM whatsapp_imports WHERE id = ?", (imported["id"],)).fetchone()
            assert row == (source, hashlib.sha256(source).hexdigest())
            assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    assert restore(client, headers, data, "passphrase", "different passphrase").status_code == 422
    assert restore(client, headers, data, "recovery", second.headers["X-Backup-Recovery-Key"]).status_code == 422
    assert client.get(f"/api/participants/{participant}/messages").json()[0]["id"] == message
    recovered_dir = tmp_path / "recovered"
    recovered_dir.mkdir()
    (recovered_dir / "research.sqlite3").write_bytes(restore(client, headers, data, "recovery", key).content)
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(recovered_dir))
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as restored:
        assert restored.get("/api/auth/session").status_code == 401
        login = restored.post("/api/auth/login", headers={"Origin": "http://localhost"},
                              json={"username": "researcher", "password": "synthetic-password-123"})
        assert login.status_code == 200
        assert {entry["id"] for entry in restored.get(f"/api/participants/{participant}/messages").json()} >= {message}
        assert restored.get(f"/api/imports/{imported['id']}/source").content == source


def test_backup_rejects_tampering_and_requires_csrf(client):
    """Reject altered or truncated backups and requests lacking CSRF protection."""
    csrf, _ = setup_account(client)
    headers = {"Origin": "http://localhost", "X-CSRF-Token": csrf}
    assert client.post("/api/backups", json={"passphrase": "synthetic passphrase"}).status_code == 403
    response = client.post("/api/backups", headers=headers, json={"passphrase": "synthetic passphrase"})
    data = response.content
    for location in (30, len(data) // 2, len(data) - 1):
        damaged = bytearray(data)
        damaged[location] ^= 1
        assert restore(client, headers, bytes(damaged), "passphrase", "synthetic passphrase").status_code == 422
    assert restore(client, headers, data[:-10], "passphrase", "synthetic passphrase").status_code == 422
    assert restore(client, {}, data, "passphrase", "synthetic passphrase").status_code == 403


def test_previous_schema_backup_remains_supported_after_conversation_link_migration(client, tmp_path):
    """Accept an otherwise valid schema-five snapshot after the link migration."""
    setup_account(client)
    legacy = tmp_path / "legacy.sqlite3"
    with database.connection() as active, sqlite3.connect(legacy) as copied:
        active.backup(copied)
        copied.execute("DROP TABLE workflow_conversation_links")
        copied.execute("PRAGMA user_version = 5")
    backups._validate_snapshot(legacy)
    with sqlite3.connect(legacy) as copied:
        assert copied.execute("PRAGMA user_version").fetchone()[0] == 5


def test_backup_fails_if_original_media_is_corrupt(client):
    """Reject backup creation if stored original media fails integrity verification."""
    csrf, _ = setup_account(client)
    headers = {"Origin": "http://localhost", "X-CSRF-Token": csrf}
    participant = client.post("/api/participants", headers=headers, json={}).json()["id"]
    item = client.post(f"/api/participants/{participant}/media", headers={
        **headers, "X-Media-Filename": "synthetic.mp3", "X-Media-Type": "audio/mpeg",
    }, content=b"synthetic audio").json()
    with database.connection() as conn:
        row_id = conn.execute("SELECT row_id FROM media_originals WHERE id = ?", (item["id"],)).fetchone()[0]
        with conn.blobopen("media_originals", "data", row_id) as blob:
            blob.write(b"x")
    assert client.post("/api/backups", headers=headers, json={"passphrase": "synthetic passphrase"}).status_code == 500


def test_backup_retains_generated_versions_and_provenance(env, monkeypatch, tmp_path):
    """Preserve generated text and its source and study revision through recovery."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    translation = client.post(f"/api/participants/{participant}/translations", headers=headers, json={
        "message_id": message, "study_revision_id": revision, "source_language": "fr",
        "target_language": "en", "confirmed": True,
    }).json()
    backup = client.post("/api/backups", headers=headers, json={"passphrase": "synthetic passphrase"})
    assert backup.status_code == 200
    recovered = restore(client, headers, backup.content, "passphrase", "synthetic passphrase")
    assert recovered.status_code == 200
    path = tmp_path / "workflow-recovered.sqlite3"
    path.write_bytes(recovered.content)
    with sqlite3.connect(path) as conn:
        artifact = conn.execute("SELECT source_json, study_revision_id FROM workflow_artifacts WHERE id = ?",
                                (translation["id"],)).fetchone()
        assert message in artifact[0] and artifact[1] == revision
        assert conn.execute("SELECT text FROM workflow_versions WHERE artifact_id = ?",
                            (translation["id"],)).fetchone()[0] == "synthetic translated text"


def test_study_deletion_requires_fresh_backup_and_restores_all_links(env, monkeypatch, tmp_path):
    """Require a fresh backup before deletion and recover linked research records."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    original = b"[11/4/26, 12:44 PM] Participant: synthetic imported message\n"
    imported = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt",
        "content_base64": base64.b64encode(original).decode(),
    }).json()
    assert client.post(f"/api/imports/{imported['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"Participant": "participant"}}).status_code == 200
    media = client.post(f"/api/participants/{participant}/media", headers={
        **headers, "X-Media-Filename": "synthetic.mp3", "X-Media-Type": "audio/mpeg",
        "X-Media-Message-Id": message,
    }, content=b"synthetic audio").json()
    assert client.post(f"/api/participants/{participant}/notes", headers=headers,
                       json={"text": "synthetic linked note", "message_id": message}).status_code == 201
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    translation = client.post(f"/api/participants/{participant}/translations", headers=headers, json={
        "message_id": message, "study_revision_id": revision, "source_language": "fr",
        "target_language": "en", "confirmed": True,
    }).json()
    endpoint = "/api/backups/delete-study"

    def create_backup():
        """Create a backup with a study snapshot checksum."""
        response = client.post("/api/backups", headers=headers, json={
            "passphrase": "synthetic passphrase", "for_study_deletion": True,
        })
        assert response.status_code == 200
        return response

    backup = create_backup()
    body = {"confirmation": "Synthetic", "backup_checksum": backup.headers["X-Study-Snapshot-SHA256"],
            "backup_saved": True}
    assert client.post(endpoint, json=body).status_code == 403
    assert client.post(endpoint, headers=headers, json={**body, "backup_saved": False}).status_code == 403
    assert client.post(endpoint, headers=headers, json={**body, "confirmation": "synthetic"}).status_code == 422
    assert client.post(f"/api/participants/{participant}/tags", headers=headers,
                       json={"name": "new synthetic tag"}).status_code == 201
    assert client.post(endpoint, headers=headers, json=body).status_code == 409
    assert client.get(f"/api/participants/{participant}").status_code == 200

    backup = create_backup()
    body["backup_checksum"] = backup.headers["X-Study-Snapshot-SHA256"]
    assert client.post(endpoint, headers=headers, json=body).status_code == 200
    assert client.get("/api/study").json() is None
    assert client.get("/api/participants").json() == []
    assert client.get("/api/auth/session").status_code == 200
    with database.connection() as conn:
        for table in backups.STUDY_TABLES:
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM audit_events WHERE entity_type = 'participant'").fetchone()[0] == 0

    restored = restore(client, headers, backup.content, "recovery", backup.headers["X-Backup-Recovery-Key"])
    assert restored.status_code == 200
    path = tmp_path / "restored.sqlite3"
    path.write_bytes(restored.content)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT source_bytes FROM whatsapp_imports WHERE id = ?", (imported["id"],)).fetchone()[0] == original
        assert conn.execute("SELECT data, message_id FROM media_originals WHERE id = ?", (media["id"],)).fetchone() == (b"synthetic audio", message)
        assert conn.execute("SELECT message_id FROM participant_notes WHERE participant_id = ?", (participant,)).fetchone()[0] == message
        artifact = conn.execute("SELECT source_json, study_revision_id FROM workflow_artifacts WHERE id = ?", (translation["id"],)).fetchone()
        assert message in artifact[0] and artifact[1] == revision
        assert conn.execute("SELECT text FROM workflow_versions WHERE artifact_id = ?", (translation["id"],)).fetchone()[0] == "synthetic translated text"
        assert conn.execute("SELECT name FROM participant_tags WHERE participant_id = ?", (participant,)).fetchone()[0] == "new synthetic tag"


def test_study_deletion_rejects_busy_provider_and_corrupt_media(env):
    """Block study deletion while a provider is busy or original media is corrupt."""
    from app.processing_lock import _lock

    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    item = client.post(f"/api/participants/{participant}/media", headers={
        **headers, "X-Media-Filename": "synthetic.mp3", "X-Media-Type": "audio/mpeg",
    }, content=b"synthetic audio").json()
    response = client.post("/api/backups", headers=headers, json={
        "passphrase": "synthetic passphrase", "for_study_deletion": True,
    })
    body = {"confirmation": "Synthetic", "backup_checksum": response.headers["X-Study-Snapshot-SHA256"],
            "backup_saved": True}
    with _lock("provider", "deepl"):
        assert client.post("/api/backups/delete-study", headers=headers, json=body).status_code == 409
    with database.connection() as conn:
        row_id = conn.execute("SELECT row_id FROM media_originals WHERE id = ?", (item["id"],)).fetchone()[0]
        with conn.blobopen("media_originals", "data", row_id) as blob:
            blob.write(b"x")
    assert client.post("/api/backups/delete-study", headers=headers, json=body).status_code == 500
    assert client.get(f"/api/participants/{participant}").status_code == 200
