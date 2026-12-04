"""Disk-backed ZIP responses for archives that may exceed available memory."""

import tempfile
import zipfile
from collections.abc import Callable, Iterator
from typing import BinaryIO

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from . import database

CHUNK_SIZE = 1024 * 1024


class TemporaryArchiveResponse(StreamingResponse):
    """Stream a ZIP archive and close its backing file when the response ends."""

    def __init__(self, file: BinaryIO, headers: dict[str, str]) -> None:
        """Set up streaming from an already-created temporary archive."""
        self.file = file
        super().__init__(_read_and_close(file), media_type="application/zip", headers=headers)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Send the response and close the archive even on disconnect."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.file.close()


def _read_and_close(file: BinaryIO) -> Iterator[bytes]:
    """Yield archive chunks and close the file when iteration ends."""
    try:
        while chunk := file.read(CHUNK_SIZE):
            yield chunk
    finally:
        file.close()


def archive_response(
    write_contents: Callable[[zipfile.ZipFile], None], headers: dict[str, str],
    after_create: Callable[[], None] | None = None,
) -> StreamingResponse:
    """Create the archive before responding and close its temporary file on disconnect."""
    file = tempfile.TemporaryFile(dir=database.data_directory(), mode="w+b")
    try:
        with zipfile.ZipFile(file, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            write_contents(archive)
        size = file.tell()
        file.seek(0)
        if after_create is not None:
            after_create()
        return TemporaryArchiveResponse(file, {**headers, "Content-Length": str(size)})
    except BaseException:
        file.close()
        raise
