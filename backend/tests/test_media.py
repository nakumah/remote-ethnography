import hashlib
import io
import json
import zipfile

import pytest
from PIL import Image

from app import database
from test_wave1 import client, setup_account


@pytest.fixture
def workspace(client):
    """Create two participants and an original message for media tests."""
    csrf, _ = setup_account(client)
    headers = {"Origin": "http://localhost", "X-CSRF-Token": csrf}
    first = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic One"}).json()["id"]
    second = client.post("/api/participants", headers=headers, json={"pseudonym": "Synthetic Two"}).json()["id"]
    message = client.post(f"/api/participants/{first}/messages", headers=headers,
                          json={"sender": "participant", "original_text": "synthetic message"}).json()["id"]
    return client, headers, first, second, message


def image_bytes():
    """Generate a small synthetic PNG."""
    data = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(data, format="PNG")
    return data.getvalue()


def upload(client, headers, participant, data, message=None, media_type="image/png"):
    """Upload synthetic media, optionally linking it to a message."""
    extra = {"X-Media-Filename": "synthetic.png", "X-Media-Type": media_type}
    if message:
        extra["X-Media-Message-Id"] = message
    return client.post(f"/api/participants/{participant}/media", headers={**headers, **extra}, content=data)


def test_upload_timeline_playback_and_isolation(workspace):
    """Verify ownership, timeline links, original bytes, and range requests."""
    client, headers, first, second, message = workspace
    data = image_bytes()
    assert upload(client, {}, first, data).status_code == 403
    assert upload(client, headers, second, data, message).status_code == 404
    linked = upload(client, headers, first, data, message)
    assert linked.status_code == 201
    unlinked = upload(client, headers, first, b"synthetic audio", media_type="audio/mpeg")
    assert unlinked.status_code == 201
    item = linked.json()
    assert item["sha256"] == hashlib.sha256(data).hexdigest()
    timeline = client.get(f"/api/participants/{first}/timeline?limit=1").json()
    assert timeline["total"] == 2
    assert timeline["items"][0]["message"]["id"] == message
    assert timeline["items"][0]["media"][0]["id"] == item["id"]
    assert client.get(f"/api/participants/{first}/timeline?limit=1&latest=true").json()["items"][0]["media"]["id"] == unlinked.json()["id"]
    path = f"/api/participants/{first}/media/{item['id']}"
    result = client.get(path)
    assert result.content == data and result.headers["content-type"] == "image/png"
    assert result.headers["x-content-type-options"] == "nosniff"
    part = client.get(path, headers={"Range": "bytes=2-5"})
    assert part.status_code == 206 and part.content == data[2:6]
    assert part.headers["content-range"] == f"bytes 2-5/{len(data)}"
    assert client.get(path, headers={"Range": "bytes=-0"}).status_code == 416
    assert client.get(path, headers={"Range": f"bytes={'9' * 100}-"}).status_code == 416
    assert client.get(f"/api/participants/{second}/media/{item['id']}").status_code == 404
    assert client.get(f"/api/participants/{second}/timeline").json()["total"] == 0


def test_media_limits_and_rejections_are_transactional(workspace, monkeypatch):
    """Reject oversized, empty, and unsupported uploads without persisting media."""
    client, headers, first, _, _ = workspace
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_MEDIA_MAX_BYTES", "10")
    assert client.get(f"/api/participants/{first}/media-limit").json()["max_bytes"] == 10
    assert upload(client, headers, first, b"x" * 11).status_code == 413
    assert upload(client, headers, first, b"").status_code == 422
    assert upload(client, headers, first, b"bad", media_type="image/svg+xml").status_code == 415
    assert client.get(f"/api/participants/{first}/timeline").json()["total"] == 1
    with database.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM media_originals").fetchone()[0] == 0


def test_media_file_type_filter_combines_with_search_paging_and_ownership(workspace):
    """Combine file type and filename filters with scoped pagination."""
    client, headers, first, second, _ = workspace
    for participant, name, kind in [
        (first, "Synthetic photo.png", "image/png"),
        (first, "Synthetic audio.mp3", "audio/mpeg"),
        (first, "Synthetic voice.ogg", "audio/ogg"),
        (first, "Other.mp4", "video/mp4"),
        (first, "Synthetic video.ogg", "video/ogg"),
        (second, "Synthetic private.mp3", "audio/mpeg"),
    ]:
        response = client.post(f"/api/participants/{participant}/media", headers={
            **headers, "X-Media-Filename": name, "X-Media-Type": kind,
        }, content=b"synthetic bytes")
        assert response.status_code == 201
    url = f"/api/participants/{first}/media"
    assert client.get(url).json()["total"] == 5
    filtered = client.get(url, params={"q": "SYNTHETIC", "media_type": "audio", "limit": 1}).json()
    assert filtered["total"] == 2 and len(filtered["items"]) == 1
    second_page = client.get(url, params={"q": "synthetic", "media_type": "audio", "limit": 1, "offset": 1}).json()
    assert second_page["total"] == 2 and second_page["items"][0]["id"] != filtered["items"][0]["id"]
    exact = client.get(url, params={"media_type": "audio/mpeg"}).json()
    assert exact["total"] == 1 and exact["items"][0]["filename"] == "Synthetic audio.mp3"
    assert client.get(url, params={"media_type": "image"}).json()["total"] == 1
    video = client.get(url, params={"media_type": "video", "q": "synthetic"}).json()
    assert video["total"] == 1 and video["items"][0]["media_type"] == "video/ogg"
    assert client.get(url, params={"media_type": "video", "q": "missing"}).json()["total"] == 0
    assert client.get(url, params={"media_type": "application/pdf"}).status_code == 422
    assert client.get(url, params={"media_type": "audio", "offset": 999, "limit": 1}).json()["offset"] == 1
    client.cookies.clear()
    assert client.get(url, params={"media_type": "audio"}).status_code == 401


def test_link_to_confirmed_whatsapp_message(workspace):
    """Attach media to a confirmed imported message in the timeline."""
    import base64

    client, headers, first, _, _ = workspace
    source = b"[11/4/26, 12:44 PM] Participant: Synthetic imported excerpt\n"
    created = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": first, "filename": "synthetic.txt", "content_base64": base64.b64encode(source).decode(),
    }).json()
    confirmed = client.post(f"/api/imports/{created['id']}/confirm", headers=headers,
                            json={"sender_mapping": {"Participant": "participant"}})
    assert confirmed.status_code == 200
    message = client.get(f"/api/participants/{first}/messages").json()[-1]
    attached = upload(client, headers, first, image_bytes(), message["id"])
    assert attached.status_code == 201
    timeline = client.get(f"/api/participants/{first}/timeline?focus_id={message['id']}").json()
    linked = next(item for item in timeline["items"] if item["kind"] == "message" and item["message"]["id"] == message["id"])
    assert linked["media"][0]["id"] == attached.json()["id"]


@pytest.mark.parametrize("format", ["txt", "docx", "pdf"])
def test_exports_include_exact_original_and_embed_supported_images(workspace, format):
    """Preserve original media and embed eligible images in document exports."""
    client, headers, first, _, message = workspace
    original = image_bytes()
    item = upload(client, headers, first, original, message).json()
    selection = {"participant_ids": [first], "format": format}
    preview = client.post("/api/exports/preview", headers=headers, json=selection)
    assert preview.status_code == 200
    body = preview.json()
    assert item["sha256"] in body["documents"][0]["text"]
    assert f"Message ID: {message}" in body["documents"][0]["text"]
    assert ("Embedded: yes" in body["documents"][0]["text"]) == (format != "txt")
    response = client.post("/api/exports", headers=headers,
                           json={**selection, "checksum": body["checksum"], "confirmed": True})
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read(body["originals"][0]["path"]) == original
        document = archive.read(f"documents/{first}.{format}")
        if format == "docx":
            with zipfile.ZipFile(io.BytesIO(document)) as word:
                assert any(name.startswith("word/media/") for name in word.namelist())
        if format == "pdf":
            assert b"/Subtype /Image" in document


def test_deletion_archive_contains_media_and_rejects_stale_snapshot(workspace):
    """Include media in the archive and require a fresh snapshot before deletion."""
    client, headers, first, second, message = workspace
    data = image_bytes()
    item = upload(client, headers, first, data, message).json()
    other = upload(client, headers, second, data).json()
    url = f"/api/participants/{first}"
    archived = client.post(f"{url}/deletion-archive", headers=headers)
    assert archived.status_code == 200
    checksum = archived.headers["X-Participant-Snapshot-SHA256"]
    with zipfile.ZipFile(io.BytesIO(archived.content)) as archive:
        manifest = json.loads(archive.read("participant.json"))
        assert manifest["media"][0]["id"] == item["id"]
        assert archive.read(manifest["media"][0]["source_file"]) == data
    upload(client, headers, first, b"synthetic audio", media_type="audio/mpeg")
    body = {"confirmation": "Synthetic One", "archive_checksum": checksum, "archive_saved": True}
    assert client.post(f"{url}/delete", headers=headers, json=body).status_code == 409
    latest = client.post(f"{url}/deletion-archive", headers=headers)
    body["archive_checksum"] = latest.headers["X-Participant-Snapshot-SHA256"]
    assert client.post(f"{url}/delete", headers=headers, json=body).status_code == 200
    with database.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM media_originals WHERE participant_id = ?", (first,)).fetchone()[0] == 0
    assert client.get(f"/api/participants/{second}/media/{other['id']}").content == data


def test_corrupt_media_blocks_export_and_deletion_archive(workspace):
    """Fail export and deletion archives when original media is corrupted."""
    client, headers, first, _, _ = workspace
    item = upload(client, headers, first, image_bytes()).json()
    with database.connection() as conn:
        row = conn.execute("SELECT row_id FROM media_originals WHERE id = ?", (item["id"],)).fetchone()
        with conn.blobopen("media_originals", "data", row["row_id"]) as blob:
            blob.write(b"x")
    assert client.post(f"/api/participants/{first}/deletion-archive", headers=headers).status_code == 500
    assert client.post("/api/exports/preview", headers=headers,
                       json={"participant_ids": [first], "format": "txt"}).status_code == 500
