"""Rules of a request: who reports, how it is born and how its status changes."""

from __future__ import annotations

from typing import Any
import uuid

from django.db import transaction
from django.db.models import Max, QuerySet
from django.utils import timezone

from ..models import SINGLETON_PK, BacklogItem, BacklogSettings, RequestStatus
from . import screenshots


def is_admin(user: Any) -> bool:
    """Whether ``user`` handles the backlog (workspace owner or admin)."""
    return bool(
        user and user.is_authenticated and getattr(user, "is_workspace_admin", False)
    )


def can_report(user: Any) -> bool:
    """Admins always may; the others, when listed in the settings."""
    if not (user and user.is_authenticated):
        return False
    if is_admin(user):
        return True
    return BacklogSettings.load().reporters.filter(pk=user.pk).exists()


def visible_items(user: Any) -> QuerySet[BacklogItem]:
    """Admins see every request; a reporter sees only their own."""
    items = BacklogItem.objects.all()
    return items if is_admin(user) else items.filter(created_by=user)


def label_of(user: Any) -> str:
    """Full name of ``user``, or the e-mail when there is no name."""
    if user is None or not getattr(user, "pk", None):
        return ""
    return (user.get_full_name() or "").strip() or user.email


def new_count() -> int:
    """How many requests nobody looked at yet."""
    return BacklogItem.objects.filter(status=RequestStatus.NEW).count()


def create_item(
    user: Any,
    *,
    kind: str,
    description: str,
    page_url: str = "",
    page_title: str = "",
    context: dict[str, Any] | None = None,
    screenshot: Any = None,
) -> BacklogItem:
    """Register a request (and its screenshot, when one came).

    Raises :class:`~.errors.ImageRejected` or
    :class:`~.errors.StorageUnavailable`; in both cases nothing is stored.
    """
    item_id = uuid.uuid4()
    # Outside the transaction: the trip to the bucket must not hold the lock
    # that serializes the number.
    stored = screenshots.store(item_id, screenshot) if screenshot is not None else None
    try:
        with transaction.atomic():
            # The lock on the settings row serializes the number: two requests
            # sent at once cannot both get "#12".
            BacklogSettings.load()
            BacklogSettings.objects.select_for_update().get(pk=SINGLETON_PK)
            # Over EVERY row, soft-deleted ones included: a number is never
            # handed out twice.
            last = BacklogItem.all_objects.aggregate(last=Max("number"))["last"] or 0
            return BacklogItem.objects.create(
                id=item_id,
                number=last + 1,
                kind=kind,
                description=description,
                page_url=page_url[:2000],
                page_title=page_title[:300],
                context=context or {},
                created_by=user,
                created_by_label=label_of(user)[:300],
                screenshot_key=stored.key if stored else "",
                screenshot_content_type=stored.content_type if stored else "",
                screenshot_width=stored.width if stored else None,
                screenshot_height=stored.height if stored else None,
                screenshot_size=stored.size if stored else None,
            )
    except Exception:
        # Without the row nobody can name the object any more.
        if stored is not None:
            screenshots.discard(stored.key)
        raise


def update_item(
    item: BacklogItem, *, status: str | None = None, reply: str | None = None
) -> bool:
    """Change status and/or reply.

    Returns ``True`` when the request was JUST closed (done or dismissed),
    which is when whoever sent it is notified.
    """
    closed_now = False
    if reply is not None:
        item.reply = reply
    if status is not None and status != item.status:
        closed = RequestStatus.closed_states()
        if status in closed:
            closed_now = item.status not in closed
            item.closed_at = timezone.now()
        else:
            item.closed_at = None
        item.status = status
    item.save()
    return closed_now
