"""Ending sessions: one, the others, all of them, or a queryset.

Every path goes through :func:`revoke`: one UPDATE of the rows still live
(a concurrent revocation keeps its own reason), the cached state of each
session marked revoked (so its access tokens die at once), and the
``session_revoked`` signal once per user, for the sessions it ended.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from django.db.models import Q, QuerySet
from django.utils import timezone

from ...models import AuthSession
from ...signals import session_revoked
from . import legacy, state


def active(user: Any) -> QuerySet[AuthSession]:
    """Return the live sessions of ``user``: not revoked, not expired."""
    now = timezone.now()
    alive = Q(refresh_expires_at__isnull=True) | Q(refresh_expires_at__gt=now)
    return AuthSession.objects.filter(
        user=user, revoked_at__isnull=True, expires_at__gt=now
    ).filter(alive)


def listed(user: Any) -> QuerySet[AuthSession]:
    """Return the live sessions to show the user (the session list).

    Access-only tokens the SDK hands out to itself (method ``internal``, such
    as the backlog playground's) are not devices: they are left out.
    """
    return active(user).exclude(method="internal", refresh_expires_at__isnull=True)


def revoke(queryset: QuerySet[AuthSession], reason: str) -> int:
    """Revoke the sessions of ``queryset`` not yet revoked; return how many."""
    rows = list(queryset.filter(revoked_at__isnull=True).values_list("pk", "user_id"))
    if not rows:
        return 0
    now = timezone.now()
    ids = [pk for pk, _user in rows]
    pending = AuthSession.objects.filter(pk__in=ids, revoked_at__isnull=True)
    done = pending.update(revoked_at=now, revoked_reason=reason[:32], updated_at=now)
    if done != len(ids):  # a concurrent revocation won some: keep its reason
        mine = AuthSession.objects.filter(pk__in=ids, revoked_at=now)
        rows = list(mine.values_list("pk", "user_id"))
        ids = [pk for pk, _user in rows]
    state.forget(ids)
    by_user: dict[Any, list[str]] = defaultdict(list)
    for pk, user_id in rows:
        by_user[user_id].append(str(pk))
    for user_id, session_ids in by_user.items():
        session_revoked.send(
            sender=AuthSession, user_id=user_id, session_ids=session_ids, reason=reason
        )
    return len(ids)


def revoke_all(
    user: Any, reason: str, *, keep: Any = None, legacy_tokens: bool = True
) -> int:
    """Revoke every session of ``user`` except ``keep``; return how many.

    Refresh tokens issued before sessions existed are blacklisted too, unless
    ``legacy_tokens`` is off (the caller's own credential may be one).
    """
    sessions = AuthSession.objects.filter(user=user)
    if keep:
        sessions = sessions.exclude(pk=keep)
    count = revoke(sessions, reason)
    if legacy_tokens:
        count += legacy.blacklist_outstanding(user)
    return count


def revoke_one(user: Any, sid: Any, reason: str = "revoked") -> bool:
    """Revoke one live session of ``user``; ``False`` when there is none.

    Signing out a native app also stops trusting that installation for the
    second factor (its trusted devices).
    """
    from .. import trusted_devices

    found = active(user).filter(pk=sid).values_list("installation", flat=True)
    installation = found.first()
    if installation is None or not revoke(active(user).filter(pk=sid), reason):
        return False
    trusted_devices.revoke_installation(user, installation)
    return True


def revoke_others(user: Any, current: Any) -> int:
    """Revoke every session of ``user`` but ``current``; return how many.

    Without a current session (a token from before sessions), the old
    refresh tokens are left alone: one of them is the caller's. See
    :func:`legacy_remaining`.
    """
    return revoke_all(
        user, "revoked_others", keep=current, legacy_tokens=current is not None
    )


def legacy_remaining(user: Any, current: Any) -> bool:
    """Whether :func:`revoke_others` had to leave old refresh tokens alive.

    True for a caller without a session that still has unexpired refresh
    tokens from before sessions: it should refresh (which gives it a
    session) and ask again.
    """
    return current is None and legacy.has_outstanding(user)
