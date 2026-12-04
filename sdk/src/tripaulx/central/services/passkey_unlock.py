"""Unlocking a workspace with a passkey instead of its password.

Passkeys stay where they were registered: on the account, inside the schema
of the workspace. The central login only runs the ceremony against them:

- the RP ID is the one the workspace's passkeys were made for: the host of
  the workspace address (:func:`~tripaulx.tenants.services.domains.workspace_url`,
  so one RP ID for every workspace in path mode), or ``WEBAUTHN_RP_ID`` when a
  project pins it. A browser can only use it from a host that is that RP ID
  or a subdomain of it. The page is not visible here, so the host of the API
  request stands for it (a front end elsewhere must sit under the RP ID and
  be listed in ``WEBAUTHN_ORIGINS``); otherwise passkeys are not offered.
  A native app has no page: the platform already checked it against the
  domain's associated-domain file, and its signed origin is checked instead
  (:func:`tripaulx.core.mobile.native_origins`);
- the challenge is kept on the server, under the central session AND the
  workspace, for ``WEBAUTHN_CHALLENGE_TTL`` seconds, and it is popped before
  the assertion is checked: it is single use even when the check fails;
- the assertion is checked inside the workspace schema, against the passkeys
  of the accounts the directory lists for the proven e-mail there only.

A success unlocks that workspace alone. It stays unlocked while the account
is listed (active, same e-mail) and still holds that passkey.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from django.http import HttpRequest
from django.http.request import split_domain_port
from django.utils.translation import gettext as _
from django_tenants.utils import schema_context

from tripaulx.accounts.conf import app_settings as accounts_settings
from tripaulx.accounts.models import WebAuthnCredential
from tripaulx.accounts.services import passkeys
from tripaulx.accounts.services.errors import PasskeyError
from tripaulx.accounts.services.sessions import is_native
from tripaulx.core import mobile
from tripaulx.tenants.services.domains import workspace_url

from ..models import CentralSession, EntryPass
from . import directory, sessions
from .errors import CentralError

#: ``via`` of an unlock record written by a passkey (the pass method too).
VIA: str = EntryPass.Method.PASSKEY.value
_PREFIX = "tpsdk:central:passkey:"


def rp_id(request: HttpRequest, link: directory.Link) -> str | None:
    """Return the RP ID of the workspace's passkeys, if usable from this page."""
    pinned = str(accounts_settings.WEBAUTHN_RP_ID or "")
    expected = pinned or urlsplit(workspace_url(request, link.workspace)).hostname
    if is_native(request):
        return expected if expected and mobile.configured() else None
    host, _port = split_domain_port(request.get_host())
    if expected and (host == expected or host.endswith(f".{expected}")):
        return expected
    return None


def _credentials(link: directory.Link) -> list[WebAuthnCredential]:
    """Return the passkeys of the listed accounts of ``link``."""
    with schema_context(link.schema):
        return list(WebAuthnCredential.objects.filter(user__in=link.users))


def available(request: HttpRequest, link: directory.Link) -> bool:
    """Whether ``link`` can be unlocked with a passkey from this page."""
    if rp_id(request, link) is None:
        return False
    with schema_context(link.schema):
        return WebAuthnCredential.objects.filter(user__in=link.users).exists()


def _key(session: CentralSession, link: directory.Link) -> str:
    """Return where the challenge of ``session`` for ``link`` is kept."""
    return f"{_PREFIX}{session.pk}:{link.schema}"


def options(
    request: HttpRequest, session: CentralSession, link: directory.Link | None
) -> dict[str, Any]:
    """Start the ceremony for ``link``; a new call replaces the old challenge.

    A workspace that is not listed answers like one without passkeys.
    """
    rp = rp_id(request, link) if link is not None else None
    credentials = _credentials(link) if link is not None and rp else []
    if link is None or rp is None or not credentials:
        raise CentralError(
            _("This workspace cannot be unlocked with a passkey here."),
            code="passkey_unavailable",
            passkey_unavailable=True,
        )
    challenge, found = passkeys.assertion_options(credentials, rp_id=rp)
    passkeys.store_challenge(_key(session, link), challenge)
    return found


def verify(
    request: HttpRequest,
    session: CentralSession,
    link: directory.Link,
    credential: str,
) -> bool:
    """Check the assertion for ``link``; unlock it in ``session`` on success."""
    challenge = passkeys.pop_challenge(_key(session, link))
    rp = rp_id(request, link)
    if not challenge or rp is None:
        return False
    with schema_context(link.schema):
        try:
            stored = passkeys.check_assertion(
                credential,
                challenge=challenge,
                rp_id=rp,
                origins=passkeys.expected_origins_for(request, rp),
                owners=link.users,
            )
        except PasskeyError:
            return False
    record = {"uid": str(stored.user_id), "via": VIA, "cred": stored.credential_id}
    sessions.remember(session, link.schema, record)
    return True


def still_holds(link: directory.Link, record: dict[str, Any]) -> Any:
    """Return the account of a passkey record if it still has that passkey."""
    for user in link.users:
        if str(user.pk) != record.get("uid"):
            continue
        with schema_context(link.schema):
            alive = WebAuthnCredential.objects.filter(
                user=user, credential_id=str(record.get("cred", ""))
            ).exists()
        return user if alive else None
    return None
