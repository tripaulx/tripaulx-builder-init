"""Whether the session of an access token is still alive, on every request.

One cache read per authenticated request; on a miss, one primary-key query,
cached for ``SESSION_STATE_CACHE_SECONDS``. A revocation deletes the cached
state at once and, once its transaction commits, writes "revoked" for as long
as an access token can live: with a shared cache (Redis) every process stops
accepting the session immediately. A miss caches "active" only where nothing
is cached yet (``cache.add``), so a row read just before a revocation
committed never overwrites its "revoked". A cache that fails is skipped: the
database answers, so the check never fails open.
"""

from __future__ import annotations

from collections.abc import Iterable
import logging
from typing import Any
import uuid

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from ...conf import app_settings
from ...models import AuthSession
from . import lifetimes

logger = logging.getLogger(__name__)

ACTIVE = "a"
REVOKED = "r"


def key(sid: Any, schema: str | None = None) -> str:
    """Cache key of a session's state (sessions are per schema)."""
    return f"tpsdk:sid:{schema or connection.schema_name}:{sid}"


def _get(name: str) -> Any:
    """Read the cache; ``None`` when it fails."""
    try:
        return cache.get(name)
    except Exception:  # any backend error: ask the database
        logger.warning("Session state cache unavailable on read.")
        return None


def _write(values: dict[str, str], timeout: float) -> None:
    """Write the cache; a failure is logged and otherwise ignored."""
    try:
        cache.set_many(values, timeout=max(1, int(timeout)))
    except Exception:
        logger.warning("Session state cache unavailable on write.")


def _remember(name: str, value: str, timeout: float) -> None:
    """Cache what the database said, never over a value already there.

    The row may have been read just before a revocation committed; its
    "revoked" (written on commit) must win over this late "active".
    """
    try:
        if value == ACTIVE:
            cache.add(name, value, timeout=max(1, int(timeout)))
        else:
            cache.set(name, value, timeout=max(1, int(timeout)))
    except Exception:
        logger.warning("Session state cache unavailable on write.")


def _from_database(sid: Any) -> tuple[str, float]:
    """Return the state of ``sid`` and how long it may be cached."""
    row = AuthSession.objects.filter(pk=sid).values_list("revoked_at", "expires_at")
    found = row.first()
    now = timezone.now()
    ttl = float(app_settings.SESSION_STATE_CACHE_SECONDS)
    if found is None or found[0] is not None or now >= found[1]:
        return REVOKED, ttl
    return ACTIVE, min(ttl, (found[1] - now).total_seconds())


def is_active(sid: Any) -> bool:
    """Whether session ``sid`` of the current schema still accepts tokens."""
    try:
        uuid.UUID(str(sid))
    except ValueError:
        return False
    name = key(sid)
    value = _get(name)
    if value is None:
        value, ttl = _from_database(sid)
        _remember(name, value, ttl)
    return value == ACTIVE


def forget(ids: Iterable[Any]) -> None:
    """Mark revoked sessions: drop their state now, write "revoked" on commit."""
    names = [key(sid) for sid in ids]
    if not names:
        return
    try:
        cache.delete_many(names)
    except Exception:
        logger.warning("Session state cache unavailable on delete.")
    ttl = lifetimes.longest_access().total_seconds() + 60
    revoked = dict.fromkeys(names, REVOKED)
    transaction.on_commit(lambda: _write(revoked, ttl))
