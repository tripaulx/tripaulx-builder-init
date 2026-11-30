"""Store, read and discard the screen crop of a request, always encrypted.

Without a master key a request WITH a screenshot is refused and nothing is
stored; a text-only request still goes through, so what the user wrote is
never lost because of the image.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import io
import logging
from typing import Any
import uuid

from django.utils.translation import gettext as _

from tripaulx.storage import crypto
from tripaulx.storage import services as storage

from ..models import BacklogItem
from .errors import StorageUnavailable
from .images import normalize

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredScreenshot:
    """What was stored in the bucket for one request."""

    key: str
    content_type: str
    width: int
    height: int
    size: int


def store(item_id: uuid.UUID, file: Any) -> StoredScreenshot:
    """Normalize ``file`` and store it encrypted under the request's id.

    Raises :class:`~.errors.ImageRejected` for a bad image and
    :class:`StorageUnavailable` when it cannot be stored encrypted.
    """
    if not crypto.encryption_enabled():
        raise StorageUnavailable(
            _(
                "The screen crop can only be stored encrypted, and file "
                "encryption is not configured on this server. Send it without "
                "the crop."
            )
        )
    image = normalize(file)
    key = storage.build_key(
        "backlog", str(item_id), name=f"screenshot.{image.extension}"
    )
    try:
        stored = storage.upload_image(
            io.BytesIO(image.content), key, image.content_type
        )
    except storage.StorageError as exc:
        raise StorageUnavailable(str(exc)) from exc
    if not stored.encrypted:
        discard(stored.key)
        raise StorageUnavailable(
            _("The screen crop was not stored: encryption became unavailable.")
        )
    return StoredScreenshot(
        key=stored.key,
        content_type=image.content_type,
        width=image.width,
        height=image.height,
        size=len(image.content),
    )


def read(item: BacklogItem) -> Iterator[bytes]:
    """Yield the decrypted screenshot of ``item``, chunk by chunk."""
    return storage.download(item.screenshot_key)


def discard(key: str) -> None:
    """Delete an object nobody can name any more (logs instead of failing)."""
    try:
        storage.delete(key)
    except storage.StorageError:
        logger.warning("Orphan backlog screenshot left in the bucket: %s", key)
