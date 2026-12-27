"""Which channels a notification uses: the kind's rules and the person's choice."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from tripaulx.accounts.services.errors import AccountsError

from ..models import Channel, NotificationPreference
from . import push
from .kinds import NotificationKind, UnknownKind, all_kinds, get_kind


class PreferenceError(AccountsError):
    """The choice is not possible for this kind and channel."""


def _choices(user: Any) -> dict[tuple[str, str], bool]:
    """Return the explicit choices of ``user`` by (kind, channel)."""
    rows = NotificationPreference.objects.filter(user=user)
    return {
        (kind, channel): enabled
        for kind, channel, enabled in rows.values_list("kind", "channel", "enabled")
    }


def _enabled(kind: NotificationKind, channel: str, chosen: dict) -> bool:
    """Whether ``channel`` is on for ``kind`` given the explicit choices."""
    if channel in kind.locked:
        return True
    return chosen.get((kind.slug, channel), channel not in kind.opt_in)


def channels_for(user: Any, kind: NotificationKind) -> set[str]:
    """Return the channels a notification of ``kind`` goes to ``user`` by."""
    if not kind.channels:
        return set()
    chosen = _choices(user)
    return {item for item in kind.channels if _enabled(kind, item, chosen)}


def available_channels() -> list[str]:
    """Return the channels this project can deliver now."""
    return [
        channel
        for channel in Channel.values
        if channel != Channel.PUSH or push.available()
    ]


def overview(user: Any) -> dict[str, Any]:
    """Return the preferences screen: channels, and each kind with its state.

    Kinds with nothing to choose (no deliverable channel) are left out.
    """
    offered = available_channels()
    chosen = _choices(user)
    kinds = []
    for kind in all_kinds():
        channels = [
            {
                "channel": channel,
                "enabled": _enabled(kind, channel, chosen),
                "locked": channel in kind.locked,
            }
            for channel in offered
            if channel in kind.channels
        ]
        if channels:
            kinds.append(
                {
                    "kind": kind.slug,
                    "label": str(kind.label),
                    "description": str(kind.description),
                    "channels": channels,
                }
            )
    labels = dict(Channel.choices)
    return {
        "channels": [{"channel": c, "label": str(labels[c])} for c in offered],
        "kinds": kinds,
    }


def choose(user: Any, slug: str, channel: str, enabled: bool) -> None:
    """Store the choice of ``user``; refuse an unknown or locked channel."""
    try:
        kind = get_kind(slug)
    except UnknownKind:
        raise PreferenceError(
            _("Unknown kind of notification."), code="unknown_kind"
        ) from None
    if channel not in kind.channels:
        raise PreferenceError(
            _("This notification does not use this channel."), code="unknown_channel"
        )
    if channel in kind.locked and not enabled:
        raise PreferenceError(
            _("This notification cannot be turned off."), code="channel_locked"
        )
    NotificationPreference.objects.update_or_create(
        user=user, kind=slug, channel=channel, defaults={"enabled": enabled}
    )
