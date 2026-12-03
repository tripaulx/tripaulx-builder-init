"""Which refresh tokens a session still honors, and reporting a reuse.

A session honors its current generation and, inside the grace window, the
previous one (two tabs, a retried request). Any other token of the family
is a copy someone kept: the family is revoked and the reuse reported. The
refresh, the native logout and the adoption of legacy tokens share this.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import connection
from django.utils import timezone

from ...models import AuthSession
from ...signals import refresh_reuse_detected
from . import lifetimes

logger = logging.getLogger(__name__)


def in_grace(session: AuthSession, since: Any, now: Any = None) -> bool:
    """Whether ``now`` is inside the grace window that started at ``since``."""
    if since is None:
        return False
    return (now or timezone.now()) - since <= lifetimes.grace(session.channel)


def honored(session: AuthSession, gen: Any, now: Any = None) -> bool:
    """Whether a refresh token of generation ``gen`` still counts."""
    if gen == session.generation:
        return True
    return gen == session.generation - 1 and in_grace(session, session.rotated_at, now)


def report(session: AuthSession, request: Any = None) -> None:
    """Signal and audit a detected reuse (never the token itself)."""
    from tripaulx.tenants.services import audit

    logger.warning("Refresh token reuse detected; the session was revoked.")
    refresh_reuse_detected.send(
        sender=AuthSession, user_id=session.user_id, session_id=str(session.pk)
    )
    audit.record(
        "auth.refresh_reuse",
        schema=connection.schema_name,
        actor_email=getattr(session.user, "email", ""),
        request=request,
        session=str(session.pk),
    )
