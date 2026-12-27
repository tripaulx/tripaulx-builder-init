"""Send once: the task that stamps the row first is the one that sends."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from django.utils import timezone

from ..models import Notification


@contextmanager
def claimed(pk: str, stamp: str) -> Iterator[Notification | None]:
    """Yield the notification with ``stamp`` just set, or ``None``.

    ``None``: already sent, already read, deleted, or its person is inactive.
    An exception inside the block clears the stamp, so a retry sends again.
    """
    rows = Notification.objects.filter(pk=pk)
    pending = rows.filter(
        **{f"{stamp}__isnull": True}, read_at__isnull=True, user__is_active=True
    )
    if not pending.update(**{stamp: timezone.now()}):
        yield None
        return
    try:
        yield rows.select_related("user").get()
    except BaseException:
        rows.update(**{stamp: None})
        raise
