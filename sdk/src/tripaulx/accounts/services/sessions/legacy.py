"""Tokens issued before sessions existed (no ``sid`` claim).

Nobody is signed out by the upgrade. While ``SESSION_LEGACY_TOKENS`` is on:

- an access token without ``sid`` is accepted until it expires;
- a refresh token without ``sid`` is adopted on its first refresh: a new
  session (method ``legacy``) remembers its ``jti``, the old token is
  blacklisted, and the answer is a pair of the new session. A second request
  with the same token inside the grace window (two tabs) gets the current
  pair of that session; after it the token is refused and the adopting
  session revoked as a reuse (one of the two holders kept a copy).
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ...conf import app_settings
from ...models import AuthSession
from ..errors import SessionRevoked
from . import reuse
from .client import client_of
from .decode import BLACKLIST_APP, ENDED, is_blacklisted, user_of
from .issue import open_session, pair


def accepted() -> bool:
    """Whether tokens without a session are still accepted."""
    return bool(app_settings.SESSION_LEGACY_TOKENS)


def _family(jti: str) -> AuthSession | None:
    """Return the session that adopted ``jti``, locked."""
    found = AuthSession.objects.select_for_update(of=("self",)).select_related("user")
    return found.filter(legacy_jti=jti).first()


def _create(user: Any, jti: str, request: Any) -> AuthSession | None:
    """Open the adopting session; ``None`` when another request won the race."""
    try:
        with transaction.atomic():
            return open_session(
                user, request, "legacy", client=client_of(request), legacy_jti=jti
            )
    except IntegrityError:
        return None


def adopt(token: Any, request: Any = None) -> dict[str, str]:
    """Trade a refresh token without ``sid`` for a pair of a new session.

    The token again after the grace window is a copy someone kept: the
    adopting session is revoked (``reuse``) and the reuse reported.
    """
    from .revoke import revoke  # revoke imports this module

    if not accepted():
        raise SessionRevoked(ENDED)
    jti = str(token[jwt_settings.JTI_CLAIM])
    with transaction.atomic():
        session = _family(jti)
        if session is None:
            if is_blacklisted(token):
                raise InvalidToken()
            user = user_of(token)
            if user is None:
                raise SessionRevoked(ENDED)
            session = _create(user, jti, request)
            if session is not None:
                token.blacklist()
                return pair(session)
            session = _family(jti)
        now = timezone.now()
        if session is None or not session.is_active(now):
            raise InvalidToken()
        reused = not reuse.in_grace(session, session.created_at, now)
        if reused:
            revoke(AuthSession.objects.filter(pk=session.pk), "reuse")
    if reused:  # raised after the commit, so the revocation stays
        reuse.report(session, request)
        raise InvalidToken()
    return pair(session)


def _outstanding(user: Any) -> Any:
    """Return the unexpired, not blacklisted pre-session tokens of ``user``."""
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

    return OutstandingToken.objects.filter(
        user=user, blacklistedtoken__isnull=True, expires_at__gt=timezone.now()
    )


def has_outstanding(user: Any) -> bool:
    """Whether ``user`` still holds a usable pre-session refresh token."""
    return apps.is_installed(BLACKLIST_APP) and _outstanding(user).exists()


def blacklist_outstanding(user: Any) -> int:
    """Blacklist every unexpired pre-session refresh token of ``user``."""
    if not apps.is_installed(BLACKLIST_APP):
        return 0
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

    pending = list(_outstanding(user))
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=item) for item in pending], ignore_conflicts=True
    )
    return len(pending)
