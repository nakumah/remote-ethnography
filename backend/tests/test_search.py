import base64
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import database
from test_wave1 import LOCAL_HEADERS, client, setup_account


def test_search_finds_originals_notes_tags_and_preserves_participant_scope(client: TestClient):
    """Search confirmed originals and research records with participant and date filters."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    first = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic"}).json()
    second = client.post("/api/participants", headers=headers, json={"pseudonym": "Other"}).json()
    for participant in (first, second):
        response = client.post(
            f"/api/participants/{participant['id']}/messages",
            headers=headers,
            json={"sender": "participant", "original_text": "A café message"},
        )
        assert response.status_code == 201
    assert client.post(
        f"/api/participants/{first['id']}/notes",
        headers=headers,
        json={"text": "A CAFÉ note", "message_id": None},
    ).status_code == 201
    assert client.post(
        f"/api/participants/{first['id']}/tags",
        headers=headers,
        json={"name": "café"},
    ).status_code == 201
    source = b"[1/2/26, 10:00 AM] Participant: imported synthetic marker\n"
    preview = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": first["id"], "filename": "synthetic.txt",
        "content_base64": base64.b64encode(source).decode(),
    }).json()
    assert client.get("/api/search", params={"q": "imported synthetic marker"}).json()["results"] == []
    assert client.post(
        f"/api/imports/{preview['id']}/confirm", headers=headers,
        json={"sender_mapping": {"Participant": "participant"}},
    ).status_code == 200
    imported = client.get("/api/search", params={"q": "IMPORTED SYNTHETIC MARKER"}).json()
    assert len(imported["results"]) == 1
    assert imported["results"][0]["kind"] == "message"
    result = client.get(
        "/api/search", params={"q": "CAFÉ", "participant_id": first["id"]}
    ).json()
    assert {item["kind"] for item in result["results"]} == {"message", "note", "tag"}
    assert all(item["participant_id"] == first["id"] for item in result["results"])
    today = datetime.now(timezone.utc).date().isoformat()
    filtered = client.get("/api/search", params={
        "q": "café", "tag": "CAFÉ", "consent_status": "unknown",
        "date_from": today, "date_to": today,
    }).json()
    assert len(filtered["results"]) == 3
    assert all(item["participant_id"] == first["id"] for item in filtered["results"])
    assert client.get("/api/search", params={
        "q": "café", "consent_status": "withdrawn",
    }).json()["results"] == []
    assert client.get("/api/search", params={
        "q": "café", "date_from": "2026-02-02", "date_to": "2026-02-01",
    }).status_code == 422
    assert client.get("/api/search", params={"q": "  "}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "participant_id": "missing"}).status_code == 404


def test_search_preview_handles_unicode_casefold_expansion(client: TestClient):
    """Keep the match visible when preceding characters expand during casefolding."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    participant = client.post("/api/participants", headers=headers, json={}).json()
    text = "ß" * 300 + " synthetic needle " + "x" * 300
    assert client.post(
        f"/api/participants/{participant['id']}/messages",
        headers=headers,
        json={"sender": "participant", "original_text": text},
    ).status_code == 201
    result = client.get("/api/search", params={"q": "synthetic needle"}).json()
    assert len(result["results"]) == 1
    assert "synthetic needle" in result["results"][0]["preview"]


def test_search_requires_authentication(client: TestClient):
    """Reject anonymous search requests."""
    assert client.get("/api/search", params={"q": "synthetic"}).status_code == 401


def test_search_pages_beyond_original_limit_with_filters(client: TestClient):
    """Page through more than 100 scoped matches without duplicates."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    first = client.post("/api/participants", headers=headers, json={"pseudonym": "First"}).json()["id"]
    second = client.post("/api/participants", headers=headers, json={"pseudonym": "Second"}).json()["id"]
    for index in range(105):
        response = client.post(f"/api/participants/{first}/messages", headers=headers, json={
            "sender": "participant", "original_text": f"synthetic needle {index}",
        })
        assert response.status_code == 201
    assert client.post(f"/api/participants/{first}/notes", headers=headers, json={
        "text": "synthetic needle note",
    }).status_code == 201
    assert client.post(f"/api/participants/{second}/messages", headers=headers, json={
        "sender": "participant", "original_text": "synthetic needle other",
    }).status_code == 201
    params = {"q": "SYNTHETIC NEEDLE", "participant_id": first, "limit": 20}
    collected = []
    for offset in range(0, 120, 20):
        response = client.get("/api/search", params={**params, "offset": offset})
        assert response.status_code == 200
        page = response.json()
        assert page["offset"] == offset and page["limit"] == 20
        assert page["has_more"] is (offset < 100)
        collected.extend(page["results"])
    assert len(collected) == 106
    assert len({(item["kind"], item["record_id"]) for item in collected}) == 106
    assert {item["kind"] for item in collected} == {"message", "note"}
    assert all(item["participant_id"] == first for item in collected)
    legacy = client.get("/api/search", params={"q": "synthetic needle", "participant_id": first}).json()
    assert len(legacy["results"]) == 100 and legacy["truncated"]
    exact_end = client.get("/api/search", params={**params, "offset": 53, "limit": 53}).json()
    assert len(exact_end["results"]) == 53 and not exact_end["has_more"]
    beyond_end = client.get("/api/search", params={**params, "offset": 999}).json()
    assert beyond_end["results"] == [] and not beyond_end["has_more"]
    assert client.get("/api/search", params={**params, "offset": -1}).status_code == 422
    assert client.get("/api/search", params={**params, "limit": 101}).status_code == 422


def test_search_detail_returns_complete_scoped_originals_and_research(client: TestClient):
    """Return full owned content while excluding unconfirmed imports and other participants."""
    csrf, _ = setup_account(client)
    headers = {**LOCAL_HEADERS, "X-CSRF-Token": csrf}
    first = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic Person"}).json()["id"]
    second = client.post("/api/participants", headers=headers, json={"pseudonym": "Other"}).json()["id"]
    text = "begin " + "synthetic long message " * 30 + "end\nsecond line"
    message = client.post(f"/api/participants/{first}/messages", headers=headers, json={
        "sender": "participant", "original_text": text,
    }).json()["id"]
    note = client.post(f"/api/participants/{first}/notes", headers=headers, json={"text": "synthetic full note"}).json()["id"]
    tag = client.post(f"/api/participants/{first}/tags", headers=headers, json={"name": "synthetic tag"}).json()["id"]
    for kind, record, expected in [
        ("participant", first, "Synthetic Person"), ("message", message, text),
        ("note", note, "synthetic full note"), ("tag", tag, "synthetic tag"),
    ]:
        params = {"participant_id": first, "record_id": record, "kind": kind}
        assert client.get("/api/search/detail", params=params).json() == {"content": expected}
        assert client.get("/api/search/detail", params={**params, "participant_id": second}).status_code == 404
    assert client.get("/api/search/detail", params={"participant_id": first, "record_id": message, "kind": "note"}).status_code == 404
    assert client.get("/api/search/detail", params={"participant_id": first, "record_id": message, "kind": "invalid"}).status_code == 422

    source = b"[1/2/26, 10:00 AM] Participant: imported full text\n"
    imported = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": first, "filename": "synthetic.txt", "content_base64": base64.b64encode(source).decode(),
    }).json()
    with database.connection() as conn:
        import_message = conn.execute("SELECT id FROM whatsapp_import_entries WHERE import_id = ?", (imported["id"],)).fetchone()["id"]
    params = {"participant_id": first, "record_id": import_message, "kind": "message"}
    assert client.get("/api/search/detail", params=params).status_code == 404
    assert client.post(f"/api/imports/{imported['id']}/confirm", headers=headers,
                       json={"sender_mapping": {"Participant": "participant"}}).status_code == 200
    assert client.get("/api/search/detail", params=params).json() == {"content": "imported full text"}
    client.cookies.clear()
    assert client.get("/api/search/detail", params=params).status_code == 401
