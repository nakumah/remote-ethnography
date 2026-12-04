import base64
import io
import json
import sqlite3
import subprocess
import sys
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import backups, conversation_deletion, database, media, participant_deletion, research, workflows
from app.auth import router as auth_router
from app.imports import router as imports_router
from app.participants import router as participants_router
from app.search import router as search_router
from app.exports import router as exports_router


class FakeDeepL:
    """Record translation calls and optionally simulate provider failure."""
    model = "synthetic-deepl"

    def __init__(self):
        """Initialize the call log and failure switch."""
        self.calls = []
        self.fail = False

    def translate(self, key, text, source, target):
        """Record a request and return or fail with synthetic data."""
        self.calls.append((text, source, target))
        if self.fail:
            raise workflows.ProviderError("synthetic failure")
        return "synthetic translated text"


class FakeOpenAI:
    """Record draft requests and return a synthetic structured suggestion."""
    model = "synthetic-openai"

    def __init__(self):
        """Initialize the call log."""
        self.calls = []

    def generate(self, key, study, messages):
        """Record study and message inputs and return a synthetic draft."""
        self.calls.append((study, messages))
        return {"text": "synthetic draft", "rationale": "synthetic reason",
                "tags": ["routine"], "uncertainty": "uncertain",
                "missing_context": "synthetic gap"}


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Build an isolated API client with fake provider adapters and network blocked."""
    root = tmp_path / "workflow-data"
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(root))
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    def forbid_network(*args, **kwargs):
        """Fail if a test unexpectedly creates a provider HTTP client."""
        raise AssertionError("Unexpected provider HTTP client")
    monkeypatch.setattr(workflows.httpx, "Client", forbid_network)
    database.initialize_database()
    research.initialize_research_tables()
    workflows.initialize_workflow_tables()
    workflows.initialize_workflow_tables()
    media.initialize_media_tables()
    conversation_deletion.initialize_deletion_schema()
    workflows.initialize_conversation_link_schema()
    app = FastAPI()
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(backups.router, prefix="/api/backups")
    app.include_router(participants_router, prefix="/api/participants")
    app.include_router(participant_deletion.router, prefix="/api/participants")
    app.include_router(conversation_deletion.router, prefix="/api/participants")
    app.include_router(media.router, prefix="/api/participants")
    app.include_router(imports_router, prefix="/api/imports")
    app.include_router(research.router, prefix="/api")
    app.include_router(workflows.router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    app.include_router(exports_router, prefix="/api")
    deepl, openai = FakeDeepL(), FakeOpenAI()
    app.dependency_overrides[workflows.get_deepl_adapter] = lambda: deepl
    app.dependency_overrides[workflows.get_openai_adapter] = lambda: openai
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as client:
        yield client, monkeypatch, deepl, openai


def setup(client, consent="obtained"):
    """Create an account, participant, message, and study revision for workflow tests."""
    origin = {"Origin": "http://localhost"}
    account = client.post("/api/auth/setup", headers=origin, json={"username": "synthetic", "password": "synthetic-password"})
    assert account.status_code == 201
    headers = {**origin, "X-CSRF-Token": account.json()["csrf_token"]}
    participant = client.post("/api/participants", headers=headers, json={"consent_status": consent}).json()["id"]
    message = client.post(f"/api/participants/{participant}/messages", headers=headers,
                          json={"sender": "participant", "original_text": "synthetic message", "source_timestamp": "04/05/26"}).json()["id"]
    study = client.put("/api/study", headers=headers, json={
        "title": "Synthetic", "research_question": "Synthetic question",
        "description": "", "goals": "", "topics_to_explore": "",
        "topics_to_avoid": "", "desired_tone": ""}).json()
    return headers, participant, message, study["revision_id"]


def enable(client, headers, provider, policy="block"):
    """Enable a provider with the requested consent policy."""
    response = client.put(f"/api/provider-settings/{provider}", headers=headers, json={"enabled": True, "policy": policy})
    assert response.status_code == 200
    assert "does not establish consent" in response.json()["warning"]


def translation_body(message, revision, **kwargs):
    """Build a confirmed French-to-English message translation request."""
    return {"message_id": message, "study_revision_id": revision, "source_language": "fr",
            "target_language": "en", "confirmed": True, **kwargs}


def test_provider_gates_and_override_are_fail_closed(env):
    """Require configuration, consent policy, override, and confirmation before processing."""
    client, monkeypatch, deepl, _ = env
    assert client.get("/api/provider-settings/deepl").status_code == 401
    headers, participant, message, revision = setup(client, "withdrawn")
    endpoint = f"/api/participants/{participant}/translations"
    assert client.get("/api/provider-settings/deepl").json()["enabled"] is False
    assert client.put("/api/provider-settings/deepl", json={"enabled": True, "policy": "warn"}).status_code == 403
    body = translation_body(message, revision)
    assert client.post(endpoint, headers=headers, json=body).status_code == 403
    enable(client, headers, "deepl")
    assert client.post(endpoint, headers=headers, json=body).status_code == 503
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    assert client.post(endpoint, headers=headers, json={**body, "override": True}).status_code == 403
    enable(client, headers, "deepl", "warn")
    assert client.post(endpoint, headers=headers, json=body).status_code == 403
    assert client.post(endpoint, headers=headers, json={**body, "override": True, "confirmed": False}).status_code == 403
    assert not deepl.calls
    response = client.post(endpoint, headers=headers, json={**body, "override": True})
    assert response.status_code == 201
    assert len(deepl.calls) == 1
    with database.connection() as conn:
        events = [row[0] for row in conn.execute("SELECT event_type FROM audit_events")]
    assert "provider_override:deepl:withdrawn" in events
    assert "synthetic message" not in repr(events)
    assert "synthetic-key" not in repr(events)


@pytest.mark.parametrize("consent", ["unknown", "not_obtained"])
def test_other_consent_states_require_override(env, consent):
    """Require explicit override for unknown or not-obtained consent under warning policy."""
    client, monkeypatch, deepl, _ = env
    headers, participant, message, revision = setup(client, consent)
    enable(client, headers, "deepl", "warn")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    endpoint = f"/api/participants/{participant}/translations"
    body = translation_body(message, revision)
    assert client.post(endpoint, headers=headers, json=body).status_code == 403
    assert not deepl.calls
    assert client.post(endpoint, headers=headers, json={**body, "override": True}).status_code == 201


def test_translation_versions_ownership_and_failed_provider(env):
    """Enforce ownership and immutable versioning without saving failed translations."""
    client, monkeypatch, deepl, _ = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={"consent_status": "obtained"}).json()["id"]
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    endpoint = f"/api/participants/{participant}/translations"
    body = translation_body(message, revision)
    assert client.post(f"/api/participants/{other}/translations", headers=headers, json=body).status_code == 422
    assert client.post(endpoint, headers=headers, json={**body, "confirmed": False}).status_code == 403
    assert not deepl.calls
    created = client.post(endpoint, headers=headers, json=body).json()
    assert created["source"]["message"]["source_timestamp"] == "04/05/26"
    assert created["study_revision_id"] == revision
    assert created["provider"] == "deepl"
    assert created["versions"][0]["status"] == "draft"
    version_id = created["versions"][0]["id"]
    endpoint_versions = f"{endpoint}/{created['id']}/versions"
    edited = client.post(endpoint_versions, headers=headers, json={"base_version_id": version_id, "text": "synthetic edit", "status": "approved"})
    assert edited.status_code == 201
    assert [v["text"] for v in edited.json()["versions"]] == ["synthetic translated text", "synthetic edit"]
    assert client.post(endpoint_versions, headers=headers, json={"base_version_id": version_id, "text": "stale", "status": "draft"}).status_code == 409
    deepl.fail = True
    assert client.post(endpoint, headers=headers, json=body).status_code == 502
    assert len(client.get(endpoint).json()) == 1
    with pytest.raises(sqlite3.IntegrityError):
        with database.connection() as conn:
            conn.execute("UPDATE workflow_versions SET text = 'changed' WHERE id = ?", (version_id,))
    assert client.get(endpoint).json()[0] == edited.json()


def test_translation_regeneration_appends_version_and_checks_stale_base(env):
    """Append regenerated drafts only for a current base version."""
    client, monkeypatch, deepl, _ = env
    headers, participant, message, revision = setup(client)
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    endpoint = f"/api/participants/{participant}/translations"
    original = client.post(endpoint, headers=headers, json=translation_body(message, revision)).json()
    regeneration = f"{endpoint}/{original['id']}/regenerate"
    body = {"study_revision_id": revision, "base_version_id": original["versions"][0]["id"], "confirmed": True}
    regenerated = client.post(regeneration, headers=headers, json=body)
    assert regenerated.status_code == 201
    assert regenerated.json()["id"] == original["id"]
    assert [version["version"] for version in regenerated.json()["versions"]] == [1, 2]
    assert regenerated.json()["versions"][-1]["status"] == "draft"
    assert client.post(regeneration, headers=headers, json=body).status_code == 409
    assert len(deepl.calls) == 2


def test_draft_import_provenance_final_review_and_manual_send(env):
    """Preserve imported provenance and enforce approvals for review and manual actions."""
    client, monkeypatch, deepl, openai = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={"consent_status": "obtained"}).json()["id"]
    upload = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt",
        "content_base64": base64.b64encode(b"[11/4/26, 12:44 PM] Participant: Synthetic imported text\n").decode()}).json()
    assert client.post(f"/api/imports/{upload['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"Participant": "participant"}}).status_code == 200
    imported = next(m for m in client.get(f"/api/participants/{participant}/messages").json() if m["entry_method"] == "whatsapp_import")
    endpoint = f"/api/participants/{participant}/drafts"
    body = {"study_revision_id": revision, "message_ids": [message, imported["id"]], "confirmed": True}
    assert client.post(endpoint, headers=headers, json=body).status_code == 403
    enable(client, headers, "openai")
    assert client.post(endpoint, headers=headers, json=body).status_code == 503
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    assert client.post(endpoint, headers=headers, json={**body, "message_ids": [message, "not-owned"]}).status_code == 422
    assert not openai.calls
    response = client.post(endpoint, headers=headers, json=body)
    assert response.status_code == 201
    draft = response.json()
    assert [m["id"] for m in draft["source"]["messages"]] == [message, imported["id"]]
    assert draft["source"]["messages"][1]["import_id"] == upload["id"]
    assert draft["study_revision_id"] == revision
    assert draft["versions"][0]["metadata"]["missing_context"] == "synthetic gap"
    final_url = f"/api/participants/{participant}/final-reviews"
    assert client.post(final_url, headers=headers, json={"draft_version_id": draft["versions"][0]["id"], "french_text": "synthetic français", "confirmed": True}).status_code == 422
    version_url = f"{endpoint}/{draft['id']}/versions"
    approved = client.post(version_url, headers=headers, json={"base_version_id": draft["versions"][0]["id"], "text": "synthetic approved", "status": "approved"}).json()["versions"][-1]
    assert client.post(f"/api/participants/{other}/final-reviews", headers=headers, json={"draft_version_id": approved["id"], "french_text": "synthetic français", "confirmed": True}).status_code == 422
    final = client.post(final_url, headers=headers, json={"draft_version_id": approved["id"], "french_text": "synthetic français", "confirmed": True})
    assert final.status_code == 201
    assert final.json()["study_revision_id"] == revision
    action_url = f"{final_url}/{final.json()['id']}/actions"
    assert client.post(action_url, headers=headers, json={"action": "sent", "confirmed": False, "sent_at": "2026-01-02T03:04:00Z"}).status_code == 403
    assert client.post(action_url, headers=headers, json={"action": "sent", "confirmed": True}).status_code == 422
    assert client.post(action_url, headers=headers, json={"action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00"}).status_code == 422
    assert client.post(action_url, headers=headers, json={"action": "copied", "confirmed": True}).status_code == 201
    sent = client.post(action_url, headers=headers, json={
        "action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00Z", "note": "synthetic note",
    })
    assert sent.status_code == 201
    assert sent.json()["sent_at"] == "2026-01-02T03:04:00+00:00"
    assert sent.json()["note"] == "synthetic note"
    assert [a["action"] for a in client.get(final_url).json()[0]["actions"]] == ["copied", "sent"]
    rejected = client.post(version_url, headers=headers, json={"base_version_id": approved["id"], "text": "synthetic rejected", "status": "rejected"})
    assert rejected.status_code == 201
    assert client.post(action_url, headers=headers, json={"action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00Z"}).status_code == 409
    assert len(openai.calls) == 1 and not deepl.calls
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    translated = client.post(f"/api/participants/{participant}/translations", headers=headers, json={
        "draft_version_id": approved["id"], "study_revision_id": revision, "source_language": "en",
        "target_language": "fr", "confirmed": True})
    assert translated.status_code == 201
    assert translated.json()["source"]["draft_version_id"] == approved["id"]


def test_migration_and_immutable_artifact(env):
    """Check that the workflow test database reaches the current schema version."""
    _, _, _, _ = env
    with database.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6


def test_final_review_conversation_link_is_owned_confirmed_and_not_a_message_or_send(env, tmp_path):
    """Verify link ownership, confirmation, idempotency, backup, staleness, and deletion."""
    client, monkeypatch, _, _ = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={}).json()["id"]
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    base = f"/api/participants/{participant}"
    draft = client.post(base + "/drafts", headers=headers, json={
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }).json()
    version_url = base + f"/drafts/{draft['id']}/versions"
    approved = client.post(version_url, headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "Approved source", "status": "approved",
    }).json()["versions"][-1]
    review = client.post(base + "/final-reviews", headers=headers, json={
        "draft_version_id": approved["id"], "french_text": "Synthetic reviewed French", "confirmed": True,
    }).json()
    url = base + f"/final-reviews/{review['id']}/conversation-link"
    assert client.post(url, json={"confirmed": True}).status_code == 403
    assert client.post(url, headers=headers, json={"confirmed": False}).status_code == 403
    assert client.post(f"/api/participants/{other}/final-reviews/{review['id']}/conversation-link",
                       headers=headers, json={"confirmed": True}).status_code == 404
    preview = client.post(base + "/deletions/preview", headers=headers, json={"kind": "chat"}).json()
    link = client.post(url, headers=headers, json={"confirmed": True})
    assert link.status_code == 200
    assert client.post(url, headers=headers, json={"confirmed": True}).json() == link.json()
    timeline = client.get(base + "/timeline", params={"q": "reviewed French", "limit": 1}).json()
    assert timeline["total"] == 1 and timeline["items"][0]["kind"] == "final_review"
    assert timeline["items"][0]["review"]["id"] == review["id"]
    assert client.get(base + "/timeline", params={"focus_id": review["id"], "limit": 1}).json()["items"][0]["review"]["id"] == review["id"]
    assert client.get(f"/api/participants/{other}/timeline").json()["total"] == 0
    assert len(client.get(base + "/messages").json()) == 1
    saved = client.get(base + "/final-reviews").json()[0]
    assert saved["conversation_link"] == link.json() and saved["actions"] == []
    backup = client.post("/api/backups", headers=headers, json={"passphrase": "synthetic passphrase"})
    assert backup.status_code == 200
    restored = client.post("/api/backups/restore", content=backup.content, headers={
        **headers, "X-Backup-Method": "passphrase",
        "X-Backup-Secret": base64.b64encode(b"synthetic passphrase").decode(),
    })
    assert restored.status_code == 200
    snapshot = tmp_path / "linked-review.sqlite3"
    snapshot.write_bytes(restored.content)
    with sqlite3.connect(snapshot) as conn:
        assert conn.execute("SELECT review_id FROM workflow_conversation_links").fetchone()[0] == review["id"]
    assert client.post(base + "/deletions/commit", headers=headers, json={
        "kind": "chat", "confirmation": participant, "checksum": preview["checksum"],
    }).status_code == 409
    client.post(version_url, headers=headers, json={
        "base_version_id": approved["id"], "text": "Changed draft", "status": "draft",
    })
    assert client.post(url, headers=headers, json={"confirmed": True}).status_code == 409
    preview = client.post(base + "/deletions/preview", headers=headers, json={"kind": "chat"}).json()
    assert client.post(base + "/deletions/commit", headers=headers, json={
        "kind": "chat", "confirmation": participant, "checksum": preview["checksum"],
    }).status_code == 200
    assert client.get(base + "/timeline").json()["total"] == 0
    with database.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM workflow_conversation_links").fetchone()[0] == 0


def test_failed_migration_rolls_back_schema_and_version(monkeypatch, tmp_path):
    """Roll back workflow migration changes when schema creation fails."""
    root = tmp_path / "workflow-data"
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(root))
    database.initialize_database()
    research.initialize_research_tables()
    with database.connection() as conn:
        conn.execute("CREATE TABLE workflow_versions (conflict TEXT)")
    with pytest.raises(sqlite3.OperationalError):
        workflows.initialize_workflow_tables()
    with database.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'workflow_provider_settings'"
        ).fetchone() is None


def test_openai_override_failure_is_audited_and_does_not_save_partial_work(env):
    """Audit an override even when the provider fails, without saving a partial draft."""
    client, monkeypatch, _, openai = env
    headers, participant, message, revision = setup(client, "withdrawn")
    enable(client, headers, "openai", "warn")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    endpoint = f"/api/participants/{participant}/drafts"
    body = {"study_revision_id": revision, "message_ids": [message], "confirmed": True}
    assert client.post(endpoint, headers=headers, json=body).status_code == 403
    assert not openai.calls
    def failing(*args):
        """Simulate a provider error during draft generation."""
        raise workflows.ProviderError("synthetic private failure")
    monkeypatch.setattr(openai, "generate", failing)
    assert client.post(endpoint, headers=headers, json={**body, "override": True}).status_code == 502
    assert client.get(endpoint).json() == []
    assert client.patch(f"/api/participants/{participant}/consent", headers=headers,
                        json={"consent_status": "obtained"}).status_code == 200
    with database.connection() as conn:
        events = [row[0] for row in conn.execute("SELECT event_type FROM audit_events")]
    assert "provider_override:openai:withdrawn" in events


def test_http_adapters_use_only_official_urls_and_timeouts(monkeypatch):
    """Check provider URLs and safe HTTP client options without network requests."""
    calls = []

    class Response:
        """Return synthetic provider responses for captured requests."""

        def raise_for_status(self):
            """Represent a successful HTTP response."""
            pass

        def json(self):
            """Return the response shape appropriate to the captured provider URL."""
            if "deepl" in calls[-1][0]:
                return {"translations": [{"text": "synthetic translation"}]}
            return {"choices": [{"message": {"content": '{"text":"synthetic"}'}}]}

    class Client:
        """Capture provider requests and validate HTTP client options."""

        def __init__(self, **options):
            """Check timeout, redirect, and environment-proxy settings."""
            assert options["timeout"] > 0
            assert options["follow_redirects"] is False
            assert options["trust_env"] is False

        def __enter__(self):
            """Return the fake client for use as a context manager."""
            return self

        def __exit__(self, *args):
            """Finish the fake client's context manager."""
            pass

        def post(self, url, **kwargs):
            """Capture the request and return a synthetic response."""
            calls.append((url, kwargs))
            return Response()

    monkeypatch.setattr(workflows.httpx, "Client", Client)
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
    assert workflows.DeepLAdapter().translate("fake:fx", "synthetic", "fr", "en") == "synthetic translation"
    assert workflows.DeepLAdapter().translate("fake", "synthetic", "fr", "en") == "synthetic translation"
    assert workflows.OpenAIAdapter().generate("fake", {}, []) == {"text": "synthetic"}
    assert [call[0] for call in calls] == [
        "https://api-free.deepl.com/v2/translate",
        "https://api.deepl.com/v2/translate",
        "https://api.openai.com/v1/chat/completions",
    ]


def test_provider_audit_survives_unexpected_adapter_failure(env, monkeypatch):
    """Retain provider intent and override audits after an unexpected adapter error."""
    client, _, deepl, _ = env
    headers, participant, message, revision = setup(client, "withdrawn")
    enable(client, headers, "deepl", "warn")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")

    def fail(*_args):
        """Simulate an unexpected adapter exception."""
        raise RuntimeError("synthetic unexpected failure")

    monkeypatch.setattr(deepl, "translate", fail)
    with pytest.raises(RuntimeError, match="synthetic unexpected failure"):
        client.post(
            f"/api/participants/{participant}/translations",
            headers=headers,
            json=translation_body(message, revision, override=True),
        )
    with database.connection() as conn:
        events = [row["event_type"] for row in conn.execute("SELECT event_type FROM audit_events")]
    assert "provider_override:deepl:withdrawn" in events
    assert "provider_request:deepl" in events


def test_openai_requires_explicit_model_configuration(env, monkeypatch):
    """Reject missing or invalid OpenAI model configuration without saving drafts."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    enable(client, headers, "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    client.app.dependency_overrides.pop(workflows.get_openai_adapter)
    endpoint = f"/api/participants/{participant}/drafts"
    body = {"study_revision_id": revision, "message_ids": [message], "confirmed": True}
    assert client.post(endpoint, headers=headers, json=body).status_code == 503
    monkeypatch.setenv("OPENAI_MODEL", "not a valid model")
    assert client.post(endpoint, headers=headers, json=body).status_code == 503
    assert client.get(endpoint).json() == []


def test_final_review_links_current_approved_translation(env, monkeypatch):
    """Require current approved translations and reject actions after supersession."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    enable(client, headers, "deepl")
    drafts = f"/api/participants/{participant}/drafts"
    draft = client.post(drafts, headers=headers, json={
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }).json()
    draft = client.post(f"{drafts}/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "approved",
        "status": "approved",
    }).json()
    draft_version = draft["versions"][-1]["id"]
    translations = f"/api/participants/{participant}/translations"
    english = client.post(translations, headers=headers, json=translation_body(message, revision)).json()
    english = client.post(f"{translations}/{english['id']}/versions", headers=headers, json={
        "base_version_id": english["versions"][-1]["id"], "text": "synthetic English",
        "status": "approved",
    }).json()
    translated = client.post(translations, headers=headers, json={
        "draft_version_id": draft_version, "study_revision_id": revision,
        "source_language": "en", "target_language": "fr", "confirmed": True,
    }).json()
    final_url = f"/api/participants/{participant}/final-reviews"
    body = {"draft_version_id": draft_version, "translation_version_id": translated["versions"][-1]["id"],
            "participant_translation_version_id": english["versions"][-1]["id"],
            "french_text": "synthetic French", "confirmed": True}
    assert client.post(final_url, headers=headers, json=body).status_code == 422
    translated = client.post(f"{translations}/{translated['id']}/versions", headers=headers, json={
        "base_version_id": translated["versions"][-1]["id"], "text": "synthetic French",
        "status": "approved",
    }).json()
    body["translation_version_id"] = translated["versions"][-1]["id"]
    assert client.post(final_url, headers=headers, json={**body, "confirmed": False}).status_code == 403
    review = client.post(final_url, headers=headers, json=body)
    assert review.status_code == 201
    assert review.json()["translation_version_id"] == body["translation_version_id"]
    assert review.json()["participant_translation_version_id"] == body["participant_translation_version_id"]
    assert client.get(f"{final_url}/{review.json()['id']}/current").status_code == 200
    assert client.post(f"{translations}/{translated['id']}/versions", headers=headers, json={
        "base_version_id": body["translation_version_id"], "text": "rejected",
        "status": "rejected",
    }).status_code == 201
    action = client.post(f"{final_url}/{review.json()['id']}/actions", headers=headers,
                         json={"action": "copied", "confirmed": True})
    assert action.status_code == 409
    assert client.get(f"{final_url}/{review.json()['id']}/current").status_code == 409


def test_main_app_upgrades_and_restarts_existing_database(tmp_path, monkeypatch):
    """Upgrade an existing database on startup and preserve it across restarts."""
    from app.main import app

    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path / "existing-data"))
    database.initialize_database()
    research.initialize_research_tables()
    with database.connection() as conn:
        conn.execute(
            "INSERT INTO participants VALUES (?, ?, ?, ?, ?)",
            ("existing", "synthetic", "fr", "unknown", "2026-01-01"),
        )
    for _ in range(2):
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as client:
            assert client.get("/api/health").status_code == 200
            with database.connection() as conn:
                assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
                assert conn.execute(
                    "SELECT pseudonym FROM participants WHERE id = 'existing'"
                ).fetchone()[0] == "synthetic"
                assert conn.execute(
                    "SELECT COUNT(*) FROM workflow_provider_settings WHERE enabled = 0"
                ).fetchone()[0] == 2


def test_search_includes_derived_versions_and_send_notes(env, monkeypatch):
    """Search generated versions and review actions with participant-scoped details."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={}).json()["id"]
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    translation = client.post(f"/api/participants/{participant}/translations", headers=headers,
                              json=translation_body(message, revision))
    assert translation.status_code == 201
    endpoint = f"/api/participants/{participant}/drafts"
    draft = client.post(endpoint, headers=headers, json={
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }).json()
    draft = client.post(f"{endpoint}/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "unique approved draft",
        "status": "approved",
    }).json()
    review = client.post(f"/api/participants/{participant}/final-reviews", headers=headers, json={
        "draft_version_id": draft["versions"][-1]["id"], "french_text": "unique french review",
        "confirmed": True,
    }).json()
    assert client.post(f"/api/participants/{participant}/final-reviews/{review['id']}/actions", headers=headers, json={
        "action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00Z", "note": "unique followup note",
    }).status_code == 201
    for query, kind in [("synthetic translated text", "translation"), ("synthetic draft", "draft"), ("unique approved draft", "draft"),
                        ("unique french review", "final review"), ("unique followup note", "send note")]:
        results = client.get("/api/search", params={"q": query, "participant_id": participant}).json()["results"]
        assert [result["kind"] for result in results] == [kind]
        detail = client.get("/api/search/detail", params={"participant_id": participant, "record_id": results[0]["record_id"], "kind": kind})
        assert detail.status_code == 200 and query in detail.json()["content"]
        assert client.get("/api/search/detail", params={"participant_id": other, "record_id": results[0]["record_id"], "kind": kind}).status_code == 404
        if kind == "translation":
            assert client.get("/api/search/detail", params={"participant_id": participant, "record_id": results[0]["record_id"], "kind": "draft"}).status_code == 404


def test_synthetic_import_through_review_and_manual_send(env, monkeypatch):
    """Exercise import, approvals, final review, copy, and manual-send recording."""
    client, _, deepl, openai = env
    headers, participant, _, revision = setup(client)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    enable(client, headers, "deepl")
    uploaded = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt",
        "content_base64": base64.b64encode(b"[11/4/26, 12:44 PM] Participant: Synthetic imported excerpt\n").decode(),
    }).json()
    assert client.post(f"/api/imports/{uploaded['id']}/confirm", headers=headers, json={
        "sender_mapping": {"Participant": "participant"},
    }).status_code == 200
    message = next(item for item in client.get(f"/api/participants/{participant}/messages").json()
                   if item["entry_method"] == "whatsapp_import")
    base = f"/api/participants/{participant}"
    translation = client.post(f"{base}/translations", headers=headers, json=translation_body(message["id"], revision)).json()
    translation = client.post(f"{base}/translations/{translation['id']}/versions", headers=headers, json={
        "base_version_id": translation["versions"][-1]["id"], "text": "synthetic approved English",
        "status": "approved",
    }).json()
    draft = client.post(f"{base}/drafts", headers=headers, json={
        "study_revision_id": revision, "message_ids": [message["id"]], "confirmed": True,
    }).json()
    draft = client.post(f"{base}/drafts/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "synthetic approved draft",
        "status": "approved",
    }).json()
    draft_id = draft["versions"][-1]["id"]
    french = client.post(f"{base}/translations", headers=headers, json={
        "draft_version_id": draft_id, "study_revision_id": revision, "source_language": "en",
        "target_language": "fr", "confirmed": True,
    }).json()
    french = client.post(f"{base}/translations/{french['id']}/versions", headers=headers, json={
        "base_version_id": french["versions"][-1]["id"], "text": "synthetic approved French",
        "status": "approved",
    }).json()
    review = client.post(f"{base}/final-reviews", headers=headers, json={
        "draft_version_id": draft_id, "translation_version_id": french["versions"][-1]["id"],
        "participant_translation_version_id": translation["versions"][-1]["id"],
        "french_text": "synthetic approved French", "confirmed": True,
    })
    assert review.status_code == 201
    actions = f"{base}/final-reviews/{review.json()['id']}/actions"
    assert client.post(actions, headers=headers, json={"action": "copied", "confirmed": True}).status_code == 201
    assert client.post(actions, headers=headers, json={
        "action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00Z",
    }).status_code == 201
    assert len(deepl.calls) == 2 and len(openai.calls) == 1
    assert draft["source"]["messages"][0]["import_id"] == uploaded["id"]
    assert [action["action"] for action in client.get(f"{base}/final-reviews").json()[0]["actions"]] == ["copied", "sent"]


def test_participant_archive_and_permanent_deletion_are_complete_and_scoped(env, monkeypatch):
    """Archive participant records and require a fresh snapshot for scoped deletion."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={"pseudonym": "other"}).json()["id"]
    client.post(f"/api/participants/{other}/messages", headers=headers,
                json={"sender": "participant", "original_text": "other original"})
    client.post(f"/api/participants/{participant}/notes", headers=headers,
                json={"text": "synthetic note", "message_id": message})
    client.post(f"/api/participants/{participant}/tags", headers=headers, json={"name": "synthetic tag"})
    original = b"[11/4/26, 12:44 PM] Participant: Synthetic imported excerpt\n"
    uploaded = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt",
        "content_base64": base64.b64encode(original).decode(),
    }).json()
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    base = f"/api/participants/{participant}"
    draft = client.post(f"{base}/drafts", headers=headers, json={
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }).json()
    approved = client.post(f"{base}/drafts/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "approved text", "status": "approved",
    }).json()
    review = client.post(f"{base}/final-reviews", headers=headers, json={
        "draft_version_id": approved["versions"][-1]["id"], "french_text": "unsent review", "confirmed": True,
    }).json()
    assert client.post(f"{base}/final-reviews/{review['id']}/actions", headers=headers,
                       json={"action": "copied", "confirmed": True}).status_code == 201

    assert client.post(f"{base}/deletion-archive").status_code == 403
    response = client.post(f"{base}/deletion-archive", headers=headers)
    assert response.status_code == 200
    checksum = response.headers["X-Participant-Snapshot-SHA256"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        contents = json.loads(archive.read("participant.json"))
        assert archive.read(f"originals/{uploaded['id']}.txt") == original
    assert contents["participant"]["id"] == participant
    assert contents["notes"][0]["text"] == "synthetic note"
    assert contents["imports"][0]["status"] == "review_required"
    assert {version["status"] for version in contents["versions"]} == {"draft", "approved"}
    assert contents["final_reviews"][0]["french_text"] == "unsent review"
    assert contents["final_actions"][0]["action"] == "copied"
    assert contents["study_revisions"][0]["revision_id"] == revision
    assert all(event["entity_id"] != other for event in contents["audit_events"])

    body = {"confirmation": participant, "archive_checksum": checksum, "archive_saved": True}
    assert client.post(f"{base}/delete", json=body).status_code == 403
    assert client.post(f"{base}/delete", headers=headers, json={**body, "confirmation": "wrong"}).status_code == 422
    assert client.post(f"{base}/delete", headers=headers, json={**body, "archive_saved": False}).status_code == 403
    client.post(f"{base}/notes", headers=headers, json={"text": "new note"})
    assert client.post(f"{base}/delete", headers=headers, json=body).status_code == 409
    assert client.get(base).status_code == 200
    checksum = client.post(f"{base}/deletion-archive", headers=headers).headers["X-Participant-Snapshot-SHA256"]
    assert client.post(f"{base}/delete", headers=headers, json={**body, "archive_checksum": checksum}).status_code == 200
    assert client.get(base).status_code == 404
    assert client.get(f"/api/participants/{other}/messages").json()[0]["original_text"] == "other original"
    assert client.get(f"/api/imports/{uploaded['id']}").status_code == 404
    with database.connection() as conn:
        for table in ("messages", "participant_notes", "participant_tags", "whatsapp_imports",
                      "workflow_artifacts", "workflow_final_reviews"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE participant_id = ?", (participant,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM workflow_versions").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM workflow_final_actions").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM whatsapp_import_entries").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM audit_events WHERE entity_id = ?", (participant,)).fetchone()[0] == 0


def test_delete_confirmation_uses_exact_pseudonym(env):
    """Require the exact pseudonym rather than an ID or case-folded name."""
    client, _, _, _ = env
    headers, _, _, _ = setup(client)
    participant = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic Person"}).json()["id"]
    base = f"/api/participants/{participant}"
    checksum = client.post(f"{base}/deletion-archive", headers=headers).headers["X-Participant-Snapshot-SHA256"]
    body = {"confirmation": participant, "archive_checksum": checksum, "archive_saved": True}
    assert client.post(f"{base}/delete", headers=headers, json=body).status_code == 422
    assert client.post(f"{base}/delete", headers=headers, json={**body, "confirmation": "synthetic person"}).status_code == 422
    assert client.post(f"{base}/delete", headers=headers, json={**body, "confirmation": "Synthetic Person"}).status_code == 200


def test_delete_rolls_back_if_removal_fails(env):
    """Preserve participant records when deletion fails within its transaction."""
    client, _, _, _ = env
    headers, participant, message, _ = setup(client)
    base = f"/api/participants/{participant}"
    checksum = client.post(f"{base}/deletion-archive", headers=headers).headers["X-Participant-Snapshot-SHA256"]
    with database.connection() as conn:
        conn.execute("""CREATE TRIGGER synthetic_delete_failure BEFORE DELETE ON participants
                        BEGIN SELECT RAISE(ABORT, 'synthetic deletion failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="synthetic deletion failure"):
        client.post(f"{base}/delete", headers=headers, json={
            "confirmation": participant, "archive_checksum": checksum, "archive_saved": True,
        })
    assert client.get(base).status_code == 200
    assert client.get(f"{base}/messages").json()[0]["id"] == message
    assert client.post(f"{base}/deletion-archive", headers=headers).headers["X-Participant-Snapshot-SHA256"] == checksum


@pytest.mark.parametrize("provider", ["deepl", "openai"])
def test_slow_provider_allows_unrelated_writes_but_guards_consent_and_settings(env, monkeypatch, provider):
    """Allow unrelated writes while guarding participant and provider changes during processing."""
    client, _, deepl, openai = env
    headers, participant, message, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={"pseudonym": "other"}).json()["id"]
    monkeypatch.setenv("DEEPL_API_KEY" if provider == "deepl" else "OPENAI_API_KEY", "synthetic-key")
    enable(client, headers, provider)
    entered, release = threading.Event(), threading.Event()

    def wait_for_provider(*args):
        """Pause the fake provider until concurrent requests have been checked."""
        entered.set()
        if not release.wait(10):
            raise AssertionError("Synthetic provider was not released")
        if provider == "deepl":
            return "synthetic translation"
        return {"text": "synthetic draft", "rationale": "", "tags": [], "uncertainty": "", "missing_context": ""}

    adapter = deepl if provider == "deepl" else openai
    monkeypatch.setattr(adapter, "translate" if provider == "deepl" else "generate", wait_for_provider)
    base = f"/api/participants/{participant}"
    endpoint = f"{base}/translations" if provider == "deepl" else f"{base}/drafts"
    body = translation_body(message, revision) if provider == "deepl" else {
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        processing = pool.submit(client.post, endpoint, headers=headers, json=body)
        try:
            assert entered.wait(5)

            def concurrent_actions():
                """Attempt related and unrelated writes during the provider request."""
                note = client.post(f"/api/participants/{other}/notes", headers=headers, json={"text": "unrelated note"})
                consent = client.patch(f"{base}/consent", headers=headers, json={"consent_status": "withdrawn"})
                profile = client.patch(base, headers=headers, json={
                    "pseudonym": "changed", "preferred_language": "en", "consent_status": "withdrawn",
                })
                settings = client.put(f"/api/provider-settings/{provider}", headers=headers,
                                      json={"enabled": False, "policy": "block"})
                deletion = client.post(f"{base}/delete", headers=headers, json={
                    "confirmation": participant, "archive_checksum": "0" * 64, "archive_saved": True,
                })
                other_request = client.post(
                    f"/api/participants/{other}/{'translations' if provider == 'deepl' else 'drafts'}",
                    headers=headers, json=body,
                )
                return note, consent, profile, settings, deletion, other_request

            note, consent, profile, settings, deletion, other_request = pool.submit(concurrent_actions).result(timeout=5)
            assert note.status_code == 201
            for response in (consent, profile, settings, deletion, other_request):
                assert response.status_code == 409
                assert "retry" in response.json()["detail"].lower()
        finally:
            release.set()
        assert processing.result(timeout=5).status_code == 201
    assert client.patch(f"{base}/consent", headers=headers, json={"consent_status": "withdrawn"}).status_code == 200
    assert client.put(f"/api/provider-settings/{provider}", headers=headers,
                      json={"enabled": False, "policy": "block"}).status_code == 200


def test_regeneration_rejects_version_changed_during_provider_call(env, monkeypatch):
    """Discard regeneration if an edit changes the base while the provider runs."""
    client, _, deepl, _ = env
    headers, participant, message, revision = setup(client)
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "deepl")
    base = f"/api/participants/{participant}/translations"
    artifact = client.post(base, headers=headers, json=translation_body(message, revision)).json()
    entered, release = threading.Event(), threading.Event()

    def delayed_translate(*args):
        """Hold translation until a concurrent artifact edit completes."""
        entered.set()
        if not release.wait(10):
            raise AssertionError("Synthetic provider was not released")
        return "stale generated translation"

    monkeypatch.setattr(deepl, "translate", delayed_translate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        processing = pool.submit(client.post, f"{base}/{artifact['id']}/regenerate", headers=headers, json={
            "study_revision_id": revision, "base_version_id": artifact["versions"][0]["id"], "confirmed": True,
        })
        try:
            assert entered.wait(5)
            edit = pool.submit(client.post, f"{base}/{artifact['id']}/versions", headers=headers, json={
                "base_version_id": artifact["versions"][0]["id"], "text": "concurrent edit", "status": "draft",
            }).result(timeout=5)
            assert edit.status_code == 201
        finally:
            release.set()
        assert processing.result(timeout=5).status_code == 409
    versions = client.get(base).json()[0]["versions"]
    assert [version["text"] for version in versions] == ["synthetic translated text", "concurrent edit"]


def test_participant_guard_is_shared_across_processes(env):
    """Block participant changes while another process holds the participant guard."""
    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    script = (
        "import sys; from app.processing_lock import _lock; "
        "guard = _lock('participant', sys.argv[1]); guard.__enter__(); "
        "print('locked', flush=True); sys.stdin.readline(); guard.__exit__(None, None, None)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, participant], cwd=Path(__file__).resolve().parents[1],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "locked"
        response = client.patch(f"/api/participants/{participant}/consent", headers=headers,
                                json={"consent_status": "withdrawn"})
        assert response.status_code == 409
    finally:
        if process.stdin:
            process.stdin.write("\n")
            process.stdin.flush()
        process.communicate(timeout=10)
    assert process.returncode == 0
    assert client.patch(f"/api/participants/{participant}/consent", headers=headers,
                        json={"consent_status": "withdrawn"}).status_code == 200
