import base64
import io
import zipfile

import pytest
from docx import Document

from app import database
from test_workflows import enable, env, setup


@pytest.mark.parametrize("format", ["txt", "docx", "pdf"])
def test_export_contains_approved_versions_and_original_file(env, monkeypatch, format):
    """Export approved content and exact imported bytes across supported formats."""
    client, _, _, _ = env
    headers, participant, message, revision = setup(client)
    original = b"[11/4/26, 12:44 PM] Participant: Synthetic imported excerpt\n"
    upload = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "../../synthetic.txt",
        "content_base64": base64.b64encode(original).decode(),
    }).json()
    assert client.post(f"/api/imports/{upload['id']}/confirm", headers=headers, json={
        "sender_mapping": {"Participant": "participant"},
    }).status_code == 200
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    enable(client, headers, "openai")
    draft_endpoint = f"/api/participants/{participant}/drafts"
    draft = client.post(draft_endpoint, headers=headers, json={
        "study_revision_id": revision, "message_ids": [message], "confirmed": True,
    }).json()
    approved = client.post(f"{draft_endpoint}/{draft['id']}/versions", headers=headers, json={
        "base_version_id": draft["versions"][-1]["id"], "text": "approved café",
        "status": "approved",
    }).json()
    final_url = f"/api/participants/{participant}/final-reviews"
    review = client.post(final_url, headers=headers, json={
        "draft_version_id": approved["versions"][-1]["id"], "french_text": "sent café",
        "confirmed": True,
    }).json()
    assert client.post(f"{final_url}/{review['id']}/actions", headers=headers, json={
        "action": "sent", "confirmed": True, "sent_at": "2026-01-02T03:04:00Z",
    }).status_code == 201
    assert client.post(f"{draft_endpoint}/{draft['id']}/versions", headers=headers, json={
        "base_version_id": approved["versions"][-1]["id"], "text": "secret rejected version",
        "status": "rejected",
    }).status_code == 201
    selection = {"participant_ids": [participant], "format": format}
    preview = client.post("/api/exports/preview", headers=headers, json=selection)
    assert preview.status_code == 200
    content = preview.json()["documents"][0]["text"]
    assert "Synthetic imported excerpt" in content
    assert "approved café" in content and "sent café" in content
    assert "Provider-generated metadata (not independently approved)" in content
    assert "synthetic reason" in content
    assert "synthetic draft" not in content and "secret rejected version" not in content
    result = client.post("/api/exports", headers=headers, json={
        **selection, "checksum": preview.json()["checksum"], "confirmed": True,
    })
    assert result.status_code == 200
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        paths = archive.namelist()
        assert paths == [f"documents/{participant}.{format}", f"originals/{participant}/{upload['id']}.txt"]
        assert archive.read(paths[1]) == original
        document = archive.read(paths[0])
        if format == "txt":
            assert document.decode("utf-8") == content
        elif format == "docx":
            actual = "\n".join(paragraph.text for paragraph in Document(io.BytesIO(document)).paragraphs)
            assert actual == content
        else:
            assert document.startswith(b"%PDF-")


def test_export_requires_preview_and_rejects_stale_snapshot(env):
    """Require confirmation and reject an export after the preview becomes stale."""
    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    selection = {"participant_ids": [participant], "format": "txt"}
    assert client.post("/api/exports/preview", json=selection).status_code == 403
    preview = client.post("/api/exports/preview", headers=headers, json=selection).json()
    assert client.post("/api/exports", headers=headers, json={
        **selection, "checksum": preview["checksum"], "confirmed": False,
    }).status_code == 403
    assert client.post(f"/api/participants/{participant}/notes", headers=headers, json={
        "text": "new synthetic note",
    }).status_code == 201
    assert client.post("/api/exports", headers=headers, json={
        **selection, "checksum": preview["checksum"], "confirmed": True,
    }).status_code == 409


def test_pdf_preview_fails_explicitly_for_unsupported_characters(env):
    """Report unsupported PDF characters instead of silently dropping them."""
    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    assert client.post(f"/api/participants/{participant}/messages", headers=headers, json={
        "sender": "participant", "original_text": "synthetic \U0010ffff",
    }).status_code == 201
    result = client.post("/api/exports/preview", headers=headers, json={
        "participant_ids": [participant], "format": "pdf",
    })
    assert result.status_code == 422
    assert "U+10FFFF" in result.json()["detail"]


def test_export_rejects_corrupted_original(env):
    """Reject an export when an imported source fails its integrity check."""
    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    original = b"[11/4/26, 12:44 PM] Participant: synthetic\n"
    upload = client.post("/api/imports/whatsapp-text", headers=headers, json={
        "participant_id": participant, "filename": "synthetic.txt",
        "content_base64": base64.b64encode(original).decode(),
    }).json()
    with database.connection() as conn:
        conn.execute("UPDATE whatsapp_imports SET source_bytes = ? WHERE id = ?", (b"corrupted", upload["id"]))
    result = client.post("/api/exports/preview", headers=headers, json={
        "participant_ids": [participant], "format": "txt",
    })
    assert result.status_code == 500
    assert "integrity" in result.json()["detail"]


def test_word_and_pdf_accept_windows_line_endings(env):
    """Allow CRLF original text in Word and PDF exports."""
    client, _, _, _ = env
    headers, participant, _, _ = setup(client)
    assert client.post(f"/api/participants/{participant}/messages", headers=headers, json={
        "sender": "participant", "original_text": "synthetic line one\r\nsynthetic line two",
    }).status_code == 201
    for format in ("docx", "pdf"):
        selection = {"participant_ids": [participant], "format": format}
        preview = client.post("/api/exports/preview", headers=headers, json=selection)
        assert preview.status_code == 200
        result = client.post("/api/exports", headers=headers, json={
            **selection, "checksum": preview.json()["checksum"], "confirmed": True,
        })
        assert result.status_code == 200
