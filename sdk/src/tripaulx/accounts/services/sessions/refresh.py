"""Refreshing: rotate the family, or detect that a token was reused.

Inside one transaction, the session row is locked (``SELECT ... FOR
UPDATE``), so concurrent refreshes of a family queue up:

- the current generation rotates (``generation + 1``, new idle expiry);
- the previous generation, within the grace window, gets the *current*
  generation again (two tabs, a retried request): no fork;
- anything older revokes the whole family: someone kept a copy.

The verdict is decided inside the transaction and raised after it commits,
so a revocation is never rolled back with the error.
"""

from __future__ import annotations

from typing import Any
import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ...models import AuthSession
from ...models.auth_session import WEB
from ..errors import SessionExpired, SessionRevoked
from ..tokens import CLAIM_GEN, CLAIM_SID
from . import device_keys, legacy, reuse
from .client import ClientInfo, client_of
from .decode import ENDED, EXPIRED, decode, is_blacklisted
from .issue import pair
from .revoke import revoke
from .rotation import rotate, touch

OK, REVOKED, EXPIRED_STATE, REUSED = "ok", "revoked", "expired", "reused"
UNPROVEN = "unproven"


def _locked(token: Any) -> AuthSession | None:
    """Return the session the token names, for its own user, locked."""
    try:
        sid = uuid.UUID(str(token.get(CLAIM_SID)))
    except ValueError:
        return None
    owner = {
        f"user__{jwt_settings.USER_ID_FIELD}": token.get(jwt_settings.USER_ID_CLAIM)
    }
    found = AuthSession.objects.select_for_update(of=("self",)).select_related("user")
    return found.filter(pk=sid, **owner).first()


def _mismatch(session: AuthSession, client: ClientInfo) -> str:
    """Why the session must end before answering, or ``""``."""
    if client.channel != session.channel:
        return "cross_channel"
    if not client.owns(session.installation):
        return "installation_mismatch"
    if not jwt_settings.USER_AUTHENTICATION_RULE(session.user):
        return "inactive"
    return ""


def _advance(
    token: Any, client: ClientInfo, raw: str
) -> tuple[str, AuthSession | None]:
    """Decide the verdict of a refresh and apply it, in one transaction.

    A device-bound session without a valid proof changes nothing: the token
    may have left the device, and the app that holds the key goes on.
    """
    with transaction.atomic():
        session = _locked(token)
        now = timezone.now()
        if session is None or session.revoked_at is not None:
            return REVOKED, session
        if now >= session.expires_at:
            return EXPIRED_STATE, session
        reason = _mismatch(session, client)
        if reason:
            revoke(AuthSession.objects.filter(pk=session.pk), reason)
            return REVOKED, session
        if session.device_key:
            problem = device_keys.proof_problem(session.device_key, raw, client)
            if problem:
                return f"{UNPROVEN}:{problem}", session
        gen = token.get(CLAIM_GEN)
        if gen == session.generation:
            rotate(session, client, now)
        elif reuse.honored(session, gen, now):
            touch(session, client, now)
        else:
            revoke(AuthSession.objects.filter(pk=session.pk), "reuse")
            return REUSED, session
    return OK, session


def refresh(raw: str, request: Any = None) -> dict[str, Any]:
    """Trade a refresh token for a new pair; see the module docstring.

    Raises ``SessionRevoked``/``SessionExpired`` (401), or SimpleJWT's
    ``InvalidToken`` for a malformed, foreign or blacklisted token.
    """
    token = decode(raw)
    client = client_of(request)
    if CLAIM_SID not in token:
        if client.channel != WEB:  # only browsers held tokens before sessions
            raise SessionRevoked(ENDED)
        return legacy.adopt(token, request)
    if is_blacklisted(token):
        raise InvalidToken()
    verdict, session = _advance(token, client, raw)
    if verdict.startswith(UNPROVEN) and session is not None:
        device_keys.refuse(session, verdict.partition(":")[2])
    if verdict == REUSED and session is not None:
        reuse.report(session, request)
    if verdict == EXPIRED_STATE:
        raise SessionExpired(EXPIRED)
    if verdict != OK or session is None:
        raise SessionRevoked(ENDED)
    return pair(session)
