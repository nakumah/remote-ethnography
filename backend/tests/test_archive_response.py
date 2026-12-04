import asyncio
import os
import tempfile

import pytest
from starlette.requests import ClientDisconnect

from app import archive_response


def test_archive_is_delivered_in_bounded_chunks(tmp_path, monkeypatch):
    """Stream a large archive in bounded chunks and close its temporary file."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path))
    payload = os.urandom(2 * archive_response.CHUNK_SIZE + 100)
    response = archive_response.archive_response(
        lambda archive: archive.writestr("a", payload), {}
    )
    chunks = []

    async def send(message):
        """Collect nonempty response-body chunks."""
        if message["type"] == "http.response.body" and message.get("body"):
            chunks.append(message["body"])

    async def receive():
        """Supply a disconnect event to the ASGI response."""
        return {"type": "http.disconnect"}

    asyncio.run(response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send))
    assert len(chunks) >= 3
    assert all(len(chunk) <= archive_response.CHUNK_SIZE for chunk in chunks)
    assert sum(map(len, chunks)) == int(response.headers["content-length"])
    assert response.file.closed


def test_archive_closes_temporary_file_on_creation_failure(tmp_path, monkeypatch):
    """Close the temporary archive when its completion callback fails."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path))
    original = tempfile.TemporaryFile
    files = []

    def capture(*args, **kwargs):
        """Keep a reference to each created temporary file."""
        file = original(*args, **kwargs)
        files.append(file)
        return file

    monkeypatch.setattr(archive_response.tempfile, "TemporaryFile", capture)

    def fail():
        """Simulate a failure after writing the archive."""
        raise RuntimeError("synthetic failure")

    with pytest.raises(RuntimeError, match="synthetic failure"):
        archive_response.archive_response(lambda archive: archive.writestr("a", b"test"), {}, fail)
    assert files[0].closed


def test_archive_closes_temporary_file_on_disconnect(tmp_path, monkeypatch):
    """Close the temporary file when sending the response disconnects."""
    monkeypatch.setenv("RESEARCH_ETHNOGRAPHY_DATA_DIR", str(tmp_path))
    response = archive_response.archive_response(
        lambda archive: archive.writestr("a", b"synthetic data"), {}
    )

    async def send(message):
        """Simulate a disconnected client while sending the response body."""
        if message["type"] == "http.response.body":
            raise OSError("synthetic disconnect")

    async def receive():
        """Supply a disconnect event to the ASGI response."""
        return {"type": "http.disconnect"}

    with pytest.raises(ClientDisconnect):
        asyncio.run(response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send))
    assert response.file.closed
