"""The list of a person: read it, count it, mark it as read."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from ..models import Notification


def feed(user: Any, *, unread: bool = False) -> QuerySet[Notification]:
    """Return the notifications of ``user``, newest first."""
    found = Notification.objects.filter(user=user)
    return found.filter(read_at__isnull=True) if unread else found


def unread_count(user: Any) -> int:
    """Return how many notifications ``user`` has not read."""
    return feed(user, unread=True).count()


def mark_read(
    user: Any, ids: Iterable[Any] | None = None, *, url: str | None = None
) -> int:
    """Mark notifications of ``user`` as read; return how many changed.

    ``ids`` picks some (``None`` or empty: all). ``url`` picks the ones that
    open that link: call it when the person opens the page by another way.
    """
    pending = feed(user, unread=True)
    chosen = list(ids or ())
    if chosen:
        pending = pending.filter(pk__in=chosen)
    if url is not None:
        pending = pending.filter(url=url)
    now = timezone.now()
    return pending.update(read_at=now, updated_at=now)
