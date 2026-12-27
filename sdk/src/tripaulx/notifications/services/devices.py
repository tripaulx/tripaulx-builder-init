"""Push devices: one per native session, gone when the session ends."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext as _

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.errors import AccountsError

from ..models import PushDevice, PushEnvironment


class DeviceError(AccountsError):
    """The push token cannot be registered for this session."""


@transaction.atomic
def register(
    user: Any, sid: str | None, token: str, environment: str = ""
) -> PushDevice:
    """Bind ``token`` to the session ``sid`` of ``user`` (replacing its own).

    A token belongs to one app on one phone: if another session held it (the
    previous account on that phone), that one stops getting messages.
    """
    session = (
        sessions.active(user)
        .select_for_update()
        .filter(pk=sid)
        .exclude(client_kind="web")
        .first()
        if sid
        else None
    )
    if session is None:
        raise DeviceError(
            _("Sign in again to receive notifications on this device."),
            code="session_required",
        )
    digest = PushDevice.hash_token(token)
    PushDevice.all_objects.filter(token_hash=digest).exclude(session=session).delete()
    device, _created = PushDevice.all_objects.update_or_create(
        session=session,
        defaults={
            "platform": session.client_kind,
            "environment": environment or PushEnvironment.PRODUCTION,
            "token": token,
            "token_hash": digest,
        },
    )
    return device


def forget(user: Any, sid: str | None) -> None:
    """Stop push messages to the session ``sid`` of ``user``."""
    if sid:
        PushDevice.all_objects.filter(session_id=sid, session__user=user).delete()


def drop_sessions(session_ids: Iterable[str]) -> None:
    """Delete the devices of sessions that ended."""
    PushDevice.all_objects.filter(session_id__in=list(session_ids)).delete()


def reachable(user: Any) -> QuerySet[PushDevice]:
    """Return the devices of the live sessions of ``user``."""
    live = AuthSession.objects.filter(pk__in=sessions.active(user).values("pk"))
    return PushDevice.objects.filter(session__in=live)
