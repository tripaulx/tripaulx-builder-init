"""Receive an upload WITHOUT a temporary file on disk.

Django writes every upload above ``FILE_UPLOAD_MAX_MEMORY_SIZE`` to a
temporary folder: a screenshot would sit IN CLEAR on the server's disk until
the request ends, or until someone cleans the folder if the process dies
midway. The screenshot may only exist in clear in the process memory, on its
way to encryption.

The memory ceiling is the upload limit itself: past it the parser stops
reading and the view answers 400 with the right message.
"""

from __future__ import annotations

import io
from typing import Any

from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.http import HttpRequest

#: Room for the multipart body above the file (boundaries, headers, text).
MULTIPART_SLACK = 64 * 1024


class MemoryUpload(FileUploadHandler):
    """Keep the file in a ``BytesIO``, refusing anything above ``limit``.

    A refusal sets ``overflowed``: the parser drops the file field, and
    without the flag the view could not tell "too large" from "not sent".
    """

    def __init__(self, request: HttpRequest | None = None, *, limit: int) -> None:
        """Remember the byte ceiling of this upload."""
        super().__init__(request)
        self.limit = limit
        self.overflowed = False
        self._buffer: io.BytesIO | None = None

    def new_file(self, *args: Any, **kwargs: Any) -> None:
        """Start a fresh in-memory buffer for the incoming file."""
        super().new_file(*args, **kwargs)
        self._buffer = io.BytesIO()

    def receive_data_chunk(self, raw_data: bytes, start: int) -> None:
        """Append a chunk, stopping the upload once the limit is crossed."""
        if self._buffer is None:
            return None
        if self._buffer.tell() + len(raw_data) > self.limit:
            self.overflowed = True
            self._buffer = None
            # ``connection_reset=False``: the rest of the body is read and
            # thrown away, so the browser gets the 400 response and not a
            # connection cut in the middle of the upload.
            raise StopUpload(connection_reset=False)
        self._buffer.write(raw_data)
        return None

    def file_complete(self, file_size: int) -> InMemoryUploadedFile | None:
        """Hand the buffered file to the parser."""
        if self._buffer is None:
            return None
        self._buffer.seek(0)
        return InMemoryUploadedFile(
            file=self._buffer,
            field_name=self.field_name,
            name=self.file_name,
            content_type=self.content_type,
            size=file_size,
            charset=self.charset,
            content_type_extra=self.content_type_extra,
        )


def declared_too_large(request: HttpRequest, limit: int) -> bool:
    """Whether the declared body size already exceeds what can be accepted."""
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = 0
    return declared > limit + MULTIPART_SLACK
