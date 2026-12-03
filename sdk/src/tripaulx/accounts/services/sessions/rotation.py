"""Moving a session to its next generation (refresh and password change)."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from ...models import AuthSession
from . import lifetimes
from .client import ClientInfo, client_of
from .issue import pair
from .revoke import active

#: What a refresh changes on the row.
FIELDS = (
    "generation",
    "rotated_at",
    "refresh_expires_at",
    "last_seen_at",
    "last_ip",
    "user_agent",
    "app_version",
)


def rotate(session: AuthSession, client: ClientInfo, now: Any) -> None:
    """Move the session to its next generation and record the client."""
    session.generation += 1
    session.rotated_at = now
    idle = now + lifetimes.idle(session.channel)
    session.refresh_expires_at = min(idle, session.expires_at)
    touch(session, client, now)


def touch(session: AuthSession, client: ClientInfo, now: Any) -> None:
    """Record when and from where the session was last used."""
    session.last_seen_at = now
    session.last_ip = client.ip
    session.user_agent = client.user_agent or session.user_agent
    session.app_version = client.app_version or session.app_version
    session.save(update_fields=[*FIELDS, "updated_at"])


def rotate_current(user: Any, sid: Any, request: Any = None) -> dict | None:
    """Rotate the caller's own session and return its new pair.

    ``None`` when the caller has no live session here (a token from before
    sessions, one just revoked, or one of another channel or installation):
    open a new one instead.
    """
    if not sid:
        return None
    client = client_of(request)
    with transaction.atomic():
        session = active(user).select_for_update(of=("self",)).filter(pk=sid).first()
        if session is None or session.refresh_expires_at is None:
            return None
        if session.channel != client.channel or not client.owns(session.installation):
            return None
        rotate(session, client, timezone.now())
    return pair(session)
