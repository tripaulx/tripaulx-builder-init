"""Signing out: this session, the family of a refresh token, or everywhere."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ...models import AuthSession
from ..errors import AccountsError
from ..tokens import CLAIM_GEN, CLAIM_SID
from . import reuse
from .client import ClientInfo
from .decode import decode
from .revoke import revoke, revoke_all


def sid_of(request: Any) -> str | None:
    """Return the session id of the caller's access token, if any."""
    token = getattr(request, "auth", None)
    getter = getattr(token, "get", None)
    value = getter(CLAIM_SID) if callable(getter) else None
    return str(value) if value else None


def _family_of(raw: str, user: Any) -> tuple[str | None, Any]:
    """Return the session id of a refresh token of ``user`` (or the token)."""
    try:
        token = decode(raw)
    except (AccountsError, InvalidToken):
        return None, None
    owner = str(getattr(user, jwt_settings.USER_ID_FIELD))
    if str(token.get(jwt_settings.USER_ID_CLAIM)) != owner:
        return None, None
    sid = token.get(CLAIM_SID)
    return (str(sid), None) if sid else (None, token)


def logout(user: Any, bearer_sid: str | None, raw_refresh: str = "") -> int:
    """End the bearer's session and the family of ``raw_refresh``.

    Leaving always works: an unreadable or foreign refresh token is ignored.
    A token from before sessions is blacklisted, as it used to be.
    """
    ids = {bearer_sid} if bearer_sid else set()
    if raw_refresh:
        sid, old = _family_of(raw_refresh, user)
        if sid:
            ids.add(sid)
        elif old is not None:
            old.blacklist()
    if not ids:
        return 0
    return revoke(AuthSession.objects.filter(user=user, pk__in=ids), "logout")


def logout_everywhere(user: Any) -> int:
    """End every session of ``user``, the current one included."""
    return revoke_all(user, "logout_everywhere")


def family(raw: str, client: ClientInfo) -> tuple[AuthSession | None, Any]:
    """Return the session and the ``gen`` of a refresh token from ``client``.

    Any generation is returned (the caller decides); an unreadable, expired
    or foreign token, or one of another installation, gives ``(None, None)``.
    """
    try:
        token = decode(raw)
    except (AccountsError, InvalidToken):
        return None, None
    owner = {
        f"user__{jwt_settings.USER_ID_FIELD}": token.get(jwt_settings.USER_ID_CLAIM)
    }
    try:
        found = AuthSession.objects.select_related("user").filter(
            pk=token.get(CLAIM_SID), **owner
        )
        session = found.first()
    except (ValidationError, ValueError):
        return None, None
    if session is None or not client.owns(session.installation):
        return None, None
    return session, token.get(CLAIM_GEN)


def _reused(session: AuthSession | None, gen: Any, request: Any) -> bool:
    """Revoke and report a live family presented with a stale generation."""
    if session is None or not session.is_active() or reuse.honored(session, gen):
        return False
    if revoke(AuthSession.objects.filter(pk=session.pk), "reuse"):
        reuse.report(session, request)
    return True


def logout_native(
    client: ClientInfo,
    raw_refresh: str = "",
    user: Any = None,
    bearer_sid: str | None = None,
    everywhere: bool = False,
    request: Any = None,
) -> bool:
    """Sign a native app out; ``False`` when ``everywhere`` lacks a credential.

    Ends the family of ``raw_refresh`` and the bearer's session, and stops
    trusting the installation for the second factor. Any generation ends its
    family (a logout with an expired access token works), but only the
    current one (or the previous, inside the grace window) proves who is
    asking: an older one is a reuse, revoked and reported as such.
    ``everywhere`` needs a valid bearer or a current refresh token.
    """
    from .. import trusted_devices

    session, gen = family(raw_refresh, client) if raw_refresh else (None, None)
    stale = _reused(session, gen, request)
    alive = session is not None and not stale and session.is_active()
    owner = user if user is not None else (session.user if alive else None)
    if everywhere:
        if owner is None:
            return False
        logout_everywhere(owner)
        return True
    ids = {bearer_sid} if bearer_sid else set()
    if session is not None:
        ids.add(str(session.pk))
    revoke(AuthSession.objects.filter(pk__in=ids), "logout")
    for person in {owner, session.user if session is not None else None} - {None}:
        trusted_devices.revoke_installation(person, client.installations())
    return True
