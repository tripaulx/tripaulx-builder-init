"""Opening a session and building the tokens of its current generation.

Tokens are built with explicit claims, not ``RefreshToken.for_user``: no
``OutstandingToken`` row is written, because :class:`AuthSession` is the
source of truth. Each token carries ``schema``, ``sid`` and ``gen``; the
refresh ``exp`` is the session's ``refresh_expires_at`` and the access
``exp`` never passes the session's ``expires_at``.

A native session's answer also says how long each token lives, in seconds
(``access_expires_in``, ``refresh_expires_in``): the app schedules its
refreshes from them and never decodes a token.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from django.db import connection
from django.utils import timezone
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import AccessToken, Token
from rest_framework_simplejwt.utils import get_md5_hash_password

from ...models import AuthSession
from ...models.auth_session import NATIVE
from ..tokens import CLAIM_GEN, CLAIM_SCHEMA, CLAIM_SID, TenantRefreshToken
from . import device_keys, lifetimes
from .client import ClientInfo, client_of


def open_session(
    user: Any,
    request: Any = None,
    method: str = "",
    *,
    client: ClientInfo | None = None,
    access_only: bool = False,
    legacy_jti: str = "",
) -> AuthSession:
    """Create the session of a sign-in in the current schema.

    ``access_only`` opens a session that ends with its one access token (no
    refresh): the support entry of platform staff, internal tools.
    ``legacy_jti`` names the pre-session refresh token it adopts.

    A native sign-in passes the app attestation first (``ATTESTATION_MODE``)
    and is bound to the device key it sent (see :mod:`.device_keys`).
    """
    from ..attestation import gate

    info = client or client_of(request)
    attested = gate.check(info)
    device_key = device_keys.bind(info)
    now = timezone.now()
    channel = info.channel
    if access_only:
        expires_at, refresh_at = now + lifetimes.access(channel), None
    else:
        expires_at = now + lifetimes.max_age(channel)
        refresh_at = min(now + lifetimes.idle(channel), expires_at)
    return AuthSession.objects.create(
        user=user,
        client_kind=info.client_kind,
        method=(method or "")[:32],
        installation=info.installation,
        device_name=info.device_name[:120],
        app_version=info.app_version[:40],
        user_agent=info.user_agent,
        created_ip=info.ip,
        last_ip=info.ip,
        last_seen_at=now,
        refresh_expires_at=refresh_at,
        expires_at=expires_at,
        legacy_jti=legacy_jti,
        device_key=device_key,
        attestation=attested.result,
    )


def _stamp(token: Token, session: AuthSession, now: datetime, until: Any) -> None:
    """Set the identity claims, ``iat`` and ``exp`` of ``token``."""
    user = session.user
    token[jwt_settings.USER_ID_CLAIM] = str(getattr(user, jwt_settings.USER_ID_FIELD))
    token[CLAIM_SCHEMA] = connection.schema_name
    token[CLAIM_SID] = str(session.pk)
    token[CLAIM_GEN] = session.generation
    if jwt_settings.CHECK_REVOKE_TOKEN:
        token[jwt_settings.REVOKE_TOKEN_CLAIM] = get_md5_hash_password(user.password)
    token.set_iat(at_time=now)
    token.set_exp(from_time=now, lifetime=max(until - now, timedelta(0)))


def build_refresh(session: AuthSession) -> TenantRefreshToken:
    """Return the refresh token of the session's current generation.

    Its ``access_token`` property gives a matching access token (SimpleJWT
    copies the claims); prefer :func:`pair`, which also caps its ``exp``.
    """
    if session.refresh_expires_at is None:
        raise ValueError("An access-only session has no refresh token.")
    now = timezone.now()
    refresh = TenantRefreshToken()
    _stamp(refresh, session, now, session.refresh_expires_at)
    return refresh


def build_access(session: AuthSession, **claims: Any) -> AccessToken:
    """Return an access token of the session; ``claims`` are added as is."""
    now = timezone.now()
    access = AccessToken()
    until = min(now + lifetimes.access(session.channel), session.expires_at)
    _stamp(access, session, now, until)
    for name, value in claims.items():
        access[name] = value
    return access


def _lifetime(token: Token) -> int:
    """Return the seconds ``token`` lives (``exp - iat``)."""
    return max(0, int(token["exp"]) - int(token["iat"]))


def pair(session: AuthSession) -> dict[str, Any]:
    """Return ``{"access", "refresh"}`` of the session's current generation.

    A native session's answer adds ``token_type``, the lifetimes in seconds
    and ``session`` (its id and absolute ``expires_at``).
    """
    access, refresh = build_access(session), build_refresh(session)
    body: dict[str, Any] = {"access": str(access), "refresh": str(refresh)}
    if session.channel == NATIVE:
        body.update(
            token_type=jwt_settings.AUTH_HEADER_TYPES[0],
            access_expires_in=_lifetime(access),
            refresh_expires_in=_lifetime(refresh),
            session={"id": str(session.pk), "expires_at": session.expires_at},
        )
    return body
