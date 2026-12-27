"""Create notifications; e-mail and push leave from the worker after commit."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import IntegrityError, connection, transaction

from ..models import Channel, Notification, Tone
from ..models.notification import KEY_MAX, URL_MAX
from . import links, push
from .kinds import get_kind
from .preferences import channels_for

TITLE_MAX = 200
BODY_MAX = 1000


def _cut(text: Any, limit: int) -> str:
    """Return ``text`` trimmed to ``limit`` characters, with an ellipsis."""
    clean = str(text or "").strip()
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def notify(
    user: Any,
    kind: str,
    title: Any,
    *,
    body: Any = "",
    url: str = "",
    key: str = "",
    data: dict[str, Any] | None = None,
    tone: str = "",
    channels: Iterable[str] | None = None,
) -> Notification | None:
    """Notify ``user`` in the current workspace.

    Args:
        user: who is notified; an inactive user is not (returns ``None``).
        kind: a registered kind (:mod:`.kinds`).
        title: one line, shown in the list.
        body: optional text.
        url: a path of the app, or an https address, to open.
        key: stable id of the event. The same key again returns the
            notification that exists and sends nothing.
        data: ids and numbers for the client (stored in clear: never
            personal data).
        tone: replaces the tone of the kind.
        channels: narrows the channels of the kind for this one; it never
            overrides what the person turned off.
    """
    definition = get_kind(kind)
    tone = tone or definition.tone
    if tone not in Tone.values:
        raise ValueError(f"Unknown tone: {tone!r}")
    if len(key) > KEY_MAX:
        raise ValueError(f"The event key is longer than {KEY_MAX} characters.")
    link = links.clean(url)
    if len(link) > URL_MAX:
        raise ValueError(f"The link is longer than {URL_MAX} characters.")
    if user is None or not user.is_active:
        return None
    values = {
        "kind": definition.slug,
        "tone": tone,
        "title": _cut(title, TITLE_MAX),
        "body": _cut(body, BODY_MAX),
        "url": link,
        "data": data or {},
    }
    note, created = _store(user, key, values)
    if created:
        chosen = channels_for(user, definition)
        if channels is not None:
            chosen &= set(channels)
        _deliver(note, user, chosen)
    return note


def _store(user: Any, key: str, values: dict[str, Any]) -> tuple[Notification, bool]:
    """Create the row, or return the one that already has ``key``."""
    if not key:
        return Notification.objects.create(user=user, **values), True
    # all_objects: a soft-deleted one still holds the key.
    known = Notification.all_objects.filter(user=user, key=key)
    if found := known.first():
        return found, False
    try:
        with transaction.atomic():
            return Notification.objects.create(user=user, key=key, **values), True
    except IntegrityError:  # a concurrent call won
        return known.get(), False


def _deliver(note: Notification, user: Any, channels: set[str]) -> None:
    """Queue the e-mail and the push message for after the commit."""
    from ..tasks import send_email, send_push

    schema, pk = connection.schema_name, str(note.pk)
    if Channel.EMAIL in channels and user.email:
        transaction.on_commit(lambda: send_email.enqueue(pk, schema=schema))
    if Channel.PUSH in channels and push.available():
        transaction.on_commit(lambda: send_push.enqueue(pk, schema=schema))


def notify_many(users: Iterable[Any], kind: str, title: Any, **options: Any) -> int:
    """Notify each of ``users`` once; return how many are active."""
    unique = {user.pk: user for user in users}
    return sum(
        notify(user, kind, title, **options) is not None for user in unique.values()
    )
