import base64
import hashlib
import socket

from fastapi.testclient import TestClient

from app import database
from test_wave1 import LOCAL_HEADERS, client, setup_account


def upload(client: TestClient, participant_id: str, csrf: str, source: bytes):
    """Submit original synthetic WhatsApp bytes for preview."""
    return client.post(
        "/api/imports/whatsapp-text",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": csrf},
        json={
            "participant_id": participant_id,
            "filename": "synthetic.txt",
            "content_base64": base64.b64encode(source).decode("ascii"),
        },
    )


def participant(client: TestClient, csrf: str) -> str:
    """Create a synthetic participant and return its ID."""
    response = client.post(
        "/api/participants",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": csrf},
        json={"pseudonym": "synthetic"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_preview_confirmation_preserves_source_and_deduplicates(client: TestClient):
    """Preserve exact source and parsed entries through confirmation and duplicate upload."""
    csrf, _ = setup_account(client)
    participant_id = participant(client, csrf)
    source = (
        b"Encryption notice\r\n"
        b"[11/4/26, 12:44:11 PM] You: First line\r\nSecond line  \r\n\r\n"
        b"[11/4/26, 12:44:29 PM] - [Call]\r\n"
        b"[11/13/26, 7:24:05 AM] Participant: <voice message omitted>\r\n"
    )
    response = upload(client, participant_id, csrf, source)
    assert response.status_code == 201
    preview = response.json()
    assert preview["status"] == "review_required"
    assert preview["sha256"] == hashlib.sha256(source).hexdigest()
    assert preview["sender_labels"] == ["You", "Participant"]
    assert preview["warnings"] == []
    assert [entry["kind"] for entry in preview["entries"]] == [
        "system", "message", "system", "message"
    ]
    assert preview["entries"][1]["original_text"] == "First line\r\nSecond line  \r\n"
    assert preview["entries"][1]["source_timestamp"] == "11/4/26, 12:44:11 PM"
    assert preview["entries"][3]["original_text"] == "<voice message omitted>"
    assert client.get(f"/api/participants/{participant_id}/messages").json() == []
    with database.connection() as conn:
        stored = conn.execute(
            "SELECT source_bytes FROM whatsapp_imports WHERE id = ?", (preview["id"],)
        ).fetchone()
    assert stored["source_bytes"] == source
    downloaded = client.get(f"/api/imports/{preview['id']}/source")
    assert downloaded.status_code == 200
    assert downloaded.content == source
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    endpoint = f"/api/imports/{preview['id']}/confirm"
    assert client.post(endpoint, headers=headers, json={"sender_mapping": {"You": "researcher"}}).status_code == 422
    result = client.post(endpoint, headers=headers, json={
        "sender_mapping": {"You": "researcher", "Participant": "participant"}
    })
    assert result.status_code == 200
    assert result.json()["status"] == "confirmed"
    assert result.json()["sender_mapping"] == {"You": "researcher", "Participant": "participant"}
    messages = client.get(f"/api/participants/{participant_id}/messages").json()
    assert [message["sender"] for message in messages] == [
        "system", "researcher", "system", "participant"
    ]
    assert [message["source_sequence"] for message in messages] == [0, 1, 2, 3]
    assert all(message["import_id"] == preview["id"] for message in messages)
    assert messages[1]["original_text"] == "First line\r\nSecond line  \r\n"
    assert client.post(endpoint, headers=headers, json={"sender_mapping": {}}).status_code == 200
    duplicate = upload(client, participant_id, csrf, source).json()
    assert duplicate["duplicate"] is True
    assert duplicate["id"] == preview["id"]
    assert duplicate["sender_mapping"] == {"You": "researcher", "Participant": "participant"}
    assert len(client.get(f"/api/participants/{participant_id}/messages").json()) == 4
    with database.connection() as conn:
        audit = conn.execute(
            "SELECT event_type, actor, entity_id FROM audit_events WHERE entity_type = 'import'"
        ).fetchall()
    assert [row["event_type"] for row in audit] == [
        "whatsapp_import_created", "whatsapp_import_confirmed"
    ]
    assert all(row["actor"] == "researcher" and row["entity_id"] == preview["id"] for row in audit)


def test_message_pages_search_focus_and_participant_isolation(client: TestClient):
    """Page and search confirmed messages in both orders with ownership isolation."""
    assert client.get("/api/participants/missing/messages/page").status_code == 401
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    first = participant(client, csrf)
    other = participant(client, csrf)
    for participant_id, text in [(first, "Straße one"), (first, "café two"),
                                 (first, "Straße three"), (other, "Straße private")]:
        assert client.post(f"/api/participants/{participant_id}/messages", headers=headers,
                           json={"sender": "participant", "original_text": text}).status_code == 201
    source = b"System notice\n[1/2/26, 10:00 AM] A: Synthetic import\n"
    preview = upload(client, first, csrf, source).json()
    url = f"/api/participants/{first}/messages/page"
    assert client.get(url).json()["total"] == 3
    assert client.post(f"/api/imports/{preview['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"A": "researcher"}}).status_code == 200
    originals = client.get(f"/api/participants/{first}/messages").json()
    pages = [client.get(url, params={"limit": 2, "offset": offset}).json()
             for offset in (0, 2, 4)]
    assert all(page["total"] == 5 and page["limit"] == 2 for page in pages)
    assert [item for page in pages for item in page["items"]] == originals
    descending = [client.get(url, params={"limit": 2, "offset": offset, "order": "newest"}).json()
                  for offset in (0, 2, 4)]
    assert [item for page in descending for item in page["items"]] == list(reversed(originals))
    descending_focus = client.get(url, params={"limit": 2, "focus_id": originals[1]["id"], "order": "newest"}).json()
    assert descending_focus["offset"] == 2
    assert originals[1]["id"] in {item["id"] for item in descending_focus["items"]}
    assert client.get(url, params={"order": "newest", "latest": True, "limit": 2}).json()["items"] == list(reversed(originals))[:2]
    assert client.get(url, params={"order": "invalid"}).status_code == 422
    latest = client.get(url, params={"limit": 2, "latest": True}).json()
    assert latest["offset"] == 4 and latest["items"] == originals[4:]
    focus = client.get(url, params={"limit": 2, "focus_id": originals[2]["id"]}).json()
    assert focus["offset"] == 2 and focus["items"] == originals[2:4]
    search = client.get(url, params={"q": "STRASSE", "selectable": True}).json()
    assert search["total"] == 2
    assert all(item["participant_id"] == first and "Straße" in item["original_text"]
               for item in search["items"])
    selectable = client.get(url, params={"selectable": True}).json()
    assert selectable["total"] == 4 and all(item["sender"] != "system" for item in selectable["items"])
    assert client.get(url, params={"offset": 999, "limit": 2}).json()["offset"] == 4
    assert client.get(url, params={"focus_id": "missing"}).status_code == 404
    assert client.get(url, params={"limit": 101}).status_code == 422
    assert client.get("/api/participants/missing/messages/page").status_code == 404


def test_unknown_format_is_retained_and_not_confirmed(client: TestClient):
    """Retain unrecognized source text but prevent confirmation."""
    csrf, _ = setup_account(client)
    participant_id = participant(client, csrf)
    source = b"Unknown synthetic chat format\nStill preserved\n"
    preview = upload(client, participant_id, csrf, source).json()
    assert preview["warnings"]
    assert preview["entries"][0]["original_text"] == source.decode().rstrip("\n")
    response = client.post(
        f"/api/imports/{preview['id']}/confirm",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": csrf},
        json={"sender_mapping": {}},
    )
    assert response.status_code == 409
    assert client.get(f"/api/imports/{preview['id']}").json()["status"] == "review_required"
    assert client.get(f"/api/participants/{participant_id}/messages").json() == []


def test_import_requires_auth_csrf_and_valid_input(client: TestClient):
    """Enforce import authorization and retain invalid encoded source for review."""
    assert client.get("/api/imports/missing").status_code == 401
    csrf, _ = setup_account(client)
    participant_id = participant(client, csrf)
    response = client.post(
        "/api/imports/whatsapp-text",
        headers=LOCAL_HEADERS,
        json={"participant_id": participant_id, "filename": "chat.txt", "content_base64": "eA=="},
    )
    assert response.status_code == 403
    invalid = upload(client, participant_id, csrf, b"\xff")
    assert invalid.status_code == 201
    preview = invalid.json()
    assert preview["warnings"]
    assert client.get(f"/api/imports/{preview['id']}/source").content == b"\xff"
    assert upload(client, "unknown", csrf, b"synthetic").status_code == 404


def test_suspicious_header_requires_review(client: TestClient):
    """Prevent confirmation when the export contains a suspicious header."""
    csrf, _ = setup_account(client)
    participant_id = participant(client, csrf)
    source = b"[1/2/26, 10:00 AM] A: One\n[1-2-26, 10:01 AM] B: Two\n"
    preview = upload(client, participant_id, csrf, source).json()
    assert preview["warnings"]
    assert client.post(
        f"/api/imports/{preview['id']}/confirm",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": csrf},
        json={"sender_mapping": {"A": "participant"}},
    ).status_code == 409


def test_import_makes_no_network_connections(client: TestClient, monkeypatch):
    """Verify that uploading and confirming an import never opens a network connection."""
    csrf, _ = setup_account(client)
    participant_id = participant(client, csrf)

    def reject_connection(*_args, **_kwargs):
        """Fail the test if an import attempts a socket connection."""
        raise AssertionError("Import must not create network connections")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    preview = upload(
        client, participant_id, csrf, b"[1/2/26, 10:00 AM] Participant: Synthetic\n"
    ).json()
    result = client.post(
        f"/api/imports/{preview['id']}/confirm",
        headers={**LOCAL_HEADERS, "X-CSRF-Token": csrf},
        json={"sender_mapping": {"Participant": "participant"}},
    )
    assert result.status_code == 200
