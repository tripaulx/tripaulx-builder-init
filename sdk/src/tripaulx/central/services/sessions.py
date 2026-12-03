"""The central session: who proved an e-mail in this client, and for how long.

The client keeps an opaque token and sends it in the ``X-Central-Session``
header. Everything else stays on the server: the e-mail (its global blind
index), the expiry and the workspaces unlocked with the password. "Sign out"
deletes the row, so nobody using the same client later walks into a workspace
without the password.

With ``CENTRAL_SESSION_COOKIE`` on, the token is not in the body: it goes in
an ``HttpOnly``, ``SameSite=Strict`` cookie limited to the central endpoints,
where scripts cannot read it. Native routes never use the cookie, and a
session only works for the kind of client that opened it (a browser, or one
app installation): see :mod:`.installations`.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from tripaulx.accounts.services import cookies
from tripaulx.accounts.services.sessions import is_native
from tripaulx.vault.pii.network import client_ip

from ..conf import app_settings
from ..models import CentralSession
from . import installations
from .errors import CentralUnauthorized

HEADER = "X-Central-Session"


def open_session(
    request: HttpRequest, index: str, opened_by: str = CentralSession.OpenedBy.DEVICE
) -> tuple[CentralSession, str]:
    """Start a session for a just-proven e-mail; return it and its token.

    ``index`` is the global blind index of the address (see :mod:`.emails`);
    ``opened_by`` is ``code`` only when a code was typed for this session.
    """
    CentralSession.purge_expired()
    return CentralSession.open(
        ttl=app_settings.CENTRAL_SESSION_SECONDS,
        email_index=index,
        opened_by=opened_by,
        issued_ip=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
        **installations.fields(request),
    )


def cookie_path() -> str:
    """Return the path every central endpoint lives under."""
    return str(reverse("central:start")).removesuffix("start/")


def _token(request: HttpRequest) -> str:
    """Return the token of the header, or of the cookie when that is on."""
    token = request.headers.get(HEADER, "")
    if token or not app_settings.CENTRAL_SESSION_COOKIE or is_native(request):
        return str(token)
    if not cookies.origin_trusted(request):
        return ""
    return str(request.COOKIES.get(app_settings.CENTRAL_SESSION_COOKIE_NAME, ""))


def attach(request: HttpRequest, response: HttpResponse, body: dict[str, Any]) -> None:
    """Move the session token of ``body`` into the cookie when that is on."""
    if not app_settings.CENTRAL_SESSION_COOKIE or is_native(request):
        return
    response.set_cookie(
        app_settings.CENTRAL_SESSION_COOKIE_NAME,
        str(body.pop("session")),
        max_age=int(body["expires_in"]),
        httponly=True,
        secure=request.is_secure() or not settings.DEBUG,
        samesite="Strict",
        path=cookie_path(),
    )


def detach(response: HttpResponse, request: HttpRequest | None = None) -> None:
    """Remove the session cookie (sign-out)."""
    if app_settings.CENTRAL_SESSION_COOKIE and not is_native(request):
        response.delete_cookie(
            app_settings.CENTRAL_SESSION_COOKIE_NAME,
            path=cookie_path(),
            samesite="Strict",
        )


def require(request: HttpRequest) -> CentralSession:
    """Return the session of the request, or refuse with 401."""
    session = CentralSession.find(_token(request))
    if session is None or not installations.matches(request, session):
        raise CentralUnauthorized(
            _("Your session expired. Sign in again."), code="session_expired"
        )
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
