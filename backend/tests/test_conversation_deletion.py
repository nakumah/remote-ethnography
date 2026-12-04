import base64
import io
import json
import zipfile

from app import conversation_deletion, database, media, research, workflows
from test_workflows import enable, env, setup


def original(client, headers, participant, payload, message=None):
    """Upload synthetic audio, optionally linked to a message."""
    headers = {**headers, "X-Media-Filename": "synthetic.mp3", "X-Media-Type": "audio/mpeg"}
    if message:
        headers["X-Media-Message-Id"] = message
    result = client.post(f"/api/participants/{participant}/media", headers=headers, content=payload)
    assert result.status_code == 201
    return result.json()["id"]


def preview(client, headers, participant, selection):
    """Request and return a successful deletion impact preview."""
    response = client.post(f"/api/participants/{participant}/deletions/preview", headers=headers, json=selection)
    assert response.status_code == 200
    return response.json()


def commit(client, headers, participant, selection, impact, confirmation=None):
    """Submit a deletion selection using the preview checksum."""
    return client.post(f"/api/participants/{participant}/deletions/commit", headers=headers, json={
        **selection, "checksum": impact["checksum"], "confirmation": confirmation or participant,
    })


def test_selected_imported_message_purges_dependencies_but_keeps_other_messages(env, monkeypatch):
    """Remove selected imported content and dependent records without removing unrelated messages."""
    client, _, _, _ = env
    headers, participant, manual, revision = setup(client)
    other = client.post("/api/participants", headers=headers, json={}).json()["id"]
    source = (b"[11/4/26, 12:44 PM] Participant: remove this synthetic message\n"
              b"[11/4/26, 12:45 PM] Participant: keep this synthetic message\n")
    payload = {"participant_id": participant, "filename": "synthetic.txt",
               "content_base64": base64.b64encode(source).decode()}
    imported = client.post("/api/imports/whatsapp-text", headers=headers, json=payload).json()
    assert client.post(f"/api/imports/{imported['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"Participant": "participant"}}).status_code == 200
    messages = client.get(f"/api/participants/{participant}/messages").json()
    selected, kept = messages[-2:]
    media_id = original(client, headers, participant, b"synthetic audio", selected["id"])
    standalone = original(client, headers, participant, b"standalone")
    assert client.post(f"/api/participants/{participant}/notes", headers=headers,
                       json={"text": "linked note", "message_id": selected["id"]}).status_code == 201
    assert client.post(f"/api/participants/{participant}/notes", headers=headers,
                       json={"text": "unlinked note"}).status_code == 201
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv("DEEPL_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    enable(client, headers, "deepl")
    draft_url = f"/api/participants/{participant}/drafts"
    draft = client.post(draft_url, headers=headers, json={
        "study_revision_id": revision, "message_ids": [manual, selected["id"]], "confirmed": True,
    }).json()
    approved = client.post(f"{draft_url}/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "approved synthetic draft", "status": "approved",
    }).json()["versions"][-1]
    translations = f"/api/participants/{participant}/translations"
    direct = client.post(translations, headers=headers, json={
        "study_revision_id": revision, "message_id": selected["id"],
        "source_language": "fr", "target_language": "en", "confirmed": True,
    }).json()
    derived = client.post(translations, headers=headers, json={
        "study_revision_id": revision, "draft_version_id": approved["id"],
        "source_language": "en", "target_language": "fr", "confirmed": True,
    }).json()
    unrelated = client.post(translations, headers=headers, json={
        "study_revision_id": revision, "message_id": manual,
        "source_language": "fr", "target_language": "en", "confirmed": True,
    }).json()
    reviews_url = f"/api/participants/{participant}/final-reviews"
    review = client.post(reviews_url, headers=headers, json={
        "draft_version_id": approved["id"], "french_text": "synthetic final", "confirmed": True,
    }).json()
    assert client.post(f"{reviews_url}/{review['id']}/actions", headers=headers,
                       json={"action": "copied", "confirmed": True}).status_code == 201
    selection = {"kind": "messages", "message_ids": [selected["id"]]}
    impact = preview(client, headers, participant, selection)
    assert {key: impact[key] for key in ("messages", "media", "notes", "artifacts", "reviews", "sources")} == {
        "messages": 1, "media": 1, "notes": 1, "artifacts": 3, "reviews": 1, "sources": 1,
    }
    assert commit(client, headers, participant, selection, impact, "wrong").status_code == 422
    assert commit(client, {}, participant, selection, impact).status_code == 403
    assert client.post(f"/api/participants/{other}/deletions/preview", headers=headers,
                       json={"kind": "media", "media_id": media_id}).status_code == 404
    assert client.post(f"/api/participants/{other}/deletions/preview", headers=headers, json=selection).status_code == 404
    assert commit(client, headers, participant, selection, impact).status_code == 200
    remaining = client.get(f"/api/participants/{participant}/messages").json()
    assert {m["id"] for m in remaining} == {manual, kept["id"]}
    assert client.get(f"/api/participants/{participant}/media/{media_id}").status_code == 404
    assert client.get(f"/api/participants/{participant}/media/{standalone}").status_code == 200
    assert [n["text"] for n in client.get(f"/api/participants/{participant}/notes").json()] == ["unlinked note"]
    assert client.get(draft_url).json() == []
    assert [a["id"] for a in client.get(translations).json()] == [unrelated["id"]]
    assert client.get(reviews_url).json() == []
    saved = client.get(f"/api/imports/{imported['id']}").json()
    assert saved["source_available"] is False
    assert client.get(f"/api/imports/{imported['id']}/source").status_code == 410
    assert client.post("/api/imports/whatsapp-text", headers=headers, json=payload).status_code == 409
    export = client.post("/api/exports/preview", headers=headers, json={"participant_ids": [participant], "format": "txt"}).json()
    assert "Original source removed after message deletion" in export["documents"][0]["text"]
    assert "remove this synthetic message" not in export["documents"][0]["text"]
    archive = client.post(f"/api/participants/{participant}/deletion-archive", headers=headers)
    with zipfile.ZipFile(io.BytesIO(archive.content)) as zipped:
        data = json.loads(zipped.read("participant.json"))
        assert data["imports"][0]["source_file"] is None
        assert not any(name.startswith("originals/") for name in zipped.namelist())
    with database.connection() as conn:
        assert conn.execute("SELECT source_bytes FROM whatsapp_imports WHERE id = ?", (imported["id"],)).fetchone()[0] == b""
        assert conn.execute("SELECT COUNT(*) FROM workflow_artifacts WHERE id IN (?, ?, ?)",
                            (draft["id"], direct["id"], derived["id"])).fetchone()[0] == 0


def test_stale_preview_and_individual_media_deletion(env):
    """Reject stale previews and allow deleting media without deleting its message."""
    client, _, _, _ = env
    headers, participant, message, _ = setup(client)
    selection = {"kind": "messages", "message_ids": [message]}
    impact = preview(client, headers, participant, selection)
    linked = original(client, headers, participant, b"linked", message)
    assert commit(client, headers, participant, selection, impact).status_code == 409
    media_selection = {"kind": "media", "media_id": linked}
    media_impact = preview(client, headers, participant, media_selection)
    assert media_impact["media"] == 1 and media_impact["messages"] == 0
    assert commit(client, headers, participant, media_selection, media_impact).status_code == 200
    assert client.get(f"/api/participants/{participant}/messages").json()[0]["id"] == message
    assert client.get(f"/api/participants/{participant}/media/{linked}").status_code == 404


def test_named_participant_requires_exact_name(env):
    """Require the participant's exact pseudonym to confirm deletion."""
    client, _, _, _ = env
    headers, participant, message, _ = setup(client)
    assert client.patch(f"/api/participants/{participant}", headers=headers, json={
        "pseudonym": "Synthetic Participant", "preferred_language": "en", "consent_status": "obtained",
    }).status_code == 200
    selection = {"kind": "messages", "message_ids": [message]}
    impact = preview(client, headers, participant, selection)
    assert commit(client, headers, participant, selection, impact, "synthetic participant").status_code == 422
    assert commit(client, headers, participant, selection, impact, "Synthetic Participant").status_code == 200


def test_clear_chat_removes_all_media_and_pending_imports_but_not_other_participant(env):
    """Clear a participant's media and pending imports while preserving another participant."""
    client, _, _, _ = env
    headers, participant, message, _ = setup(client)
    other = client.post("/api/participants", headers=headers, json={}).json()["id"]
    other_media = original(client, headers, other, b"other")
    original(client, headers, participant, b"linked", message)
    original(client, headers, participant, b"unlinked")
    pending = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "pending.txt",
        "content_base64": base64.b64encode(b"unrecognized synthetic input").decode(),
    }).json()
    selection = {"kind": "chat"}
    impact = preview(client, headers, participant, selection)
    assert impact["media"] == 2 and impact["sources"] == 1
    assert commit(client, headers, participant, selection, impact).status_code == 200
    assert client.get(f"/api/participants/{participant}/timeline").json()["total"] == 0
    assert client.get(f"/api/imports/{pending['id']}").status_code == 404
    assert client.get(f"/api/participants/{other}/media/{other_media}").status_code == 200


def test_timeline_and_repository_search_are_participant_scoped_and_paginated(env):
    """Scope timeline and media searches and verify message focus and paging."""
    client, _, _, _ = env
    headers, participant, message, _ = setup(client)
    other = client.post("/api/participants", headers=headers, json={}).json()["id"]
    original(client, headers, participant, b"first")
    original(client, headers, other, b"other")
    for i in range(32):
        assert client.post(f"/api/participants/{participant}/messages", headers=headers,
                           json={"sender": "participant", "original_text": f"synthetic MATCH {i}"}).status_code == 201
    page = client.get(f"/api/participants/{participant}/timeline?q=match&limit=10&offset=10").json()
    assert page["total"] == 32 and len(page["items"]) == 10
    assert all(item["kind"] == "message" and "MATCH" in item["message"]["original_text"] for item in page["items"])
    assert client.get(f"/api/participants/{other}/timeline?q=match").json()["total"] == 0
    media = client.get(f"/api/participants/{participant}/media?q=SYNTHE&limit=1").json()
    assert media["total"] == 1 and len(media["items"]) == 1
    assert client.get(f"/api/participants/{participant}/timeline?focus_id={message}").json()["items"][0]["message"]["id"] == message


def test_migration_from_schema_four_preserves_import_source_and_is_restart_safe(monkeypatch, tmp_path):
    """Preserve imported source bytes across a repeatable schema migration."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path))
    database.initialize_database()
    research.initialize_research_tables()
    workflows.initialize_workflow_tables()
    media.initialize_media_tables()
    with database.connection() as conn:
        conn.execute("INSERT INTO participants VALUES (?, ?, ?, ?, ?)",
                     ("p", "Synthetic", "en", "unknown", "2026-01-01"))
        conn.execute("""INSERT INTO whatsapp_imports
            (id, participant_id, filename, sha256, source_bytes, status, warnings, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ("i", "p", "chat.txt", "hash", b"synthetic source", "confirmed", "[]", "2026-01-01"))
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
    conversation_deletion.initialize_deletion_schema()
    database.initialize_database()
    research.initialize_research_tables()
    workflows.initialize_workflow_tables()
    media.initialize_media_tables()
    conversation_deletion.initialize_deletion_schema()
    with database.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
        row = conn.execute("SELECT source_bytes, source_removed FROM whatsapp_imports WHERE id = 'i'").fetchone()
        assert (row["source_bytes"], row["source_removed"]) == (b"synthetic source", 0)
