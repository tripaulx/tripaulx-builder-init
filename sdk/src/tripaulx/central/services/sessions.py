"""The central session: who proved an e-mail in this client, and for how long.

The client keeps an opaque token and sends it in the ``X-Central-Session``
header. Everything else stays on the server: the e-mail, the expiry and the
workspaces unlocked with the password. "Sign out" deletes the row, so nobody
using the same client later walks into a workspace without the password.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _

from tripaulx.accounts.services.trusted_devices import client_ip

from ..conf import app_settings
from ..models import CentralSession
from .errors import CentralUnauthorized

HEADER = "X-Central-Session"


def open_session(request: HttpRequest, email: str) -> tuple[CentralSession, str]:
    """Start a session for a just-proven ``email``; return it and its token."""
    CentralSession.purge_expired()
    return CentralSession.open(
        ttl=app_settings.CENTRAL_SESSION_SECONDS,
        email=email,
        issued_ip=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
    )


def require(request: HttpRequest) -> CentralSession:
    """Return the session of the request, or refuse with 401."""
    session = CentralSession.find(request.headers.get(HEADER, ""))
    if session is None:
        raise CentralUnauthorized(_("Your session expired. Sign in again."))
    return session


def seconds_left(session: CentralSession) -> int:
    """Return how long the session still lasts."""
    return max(0, int((session.expires_at - timezone.now()).total_seconds()))


def forget(session: CentralSession) -> None:
    """End the session and everything it unlocked."""
    CentralSession.objects.filter(pk=session.pk).delete()


def remember(session: CentralSession, schema: str, record: dict[str, Any]) -> None:
    """Mark ``schema`` as unlocked in this session."""
    session.unlocked = {**(session.unlocked or {}), schema: record}
    session.save(update_fields=["unlocked"])


def lock(session: CentralSession, schema: str) -> None:
    """Drop ``schema`` from the unlocked workspaces of this session."""
    unlocked = dict(session.unlocked or {})
    if unlocked.pop(schema, None) is not None:
        session.unlocked = unlocked
        session.save(update_fields=["unlocked"])
