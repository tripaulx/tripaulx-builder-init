"""The kinds of notification a project sends, declared in code.

From an ``AppConfig.ready``::

    register_kind(
        NotificationKind(
            "order_shipped",
            _("Order shipped"),
            tone="success",
            channels=("email", "push"),
        )
    )

A kind says which channels exist for it, which start turned off
(``opt_in``) and which cannot be turned off (``locked``).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from ..models.choices import Channel, Tone
from ..models.notification import KIND_MAX

_SLUG = re.compile(r"^[a-z][a-z0-9_.-]*$")


class UnknownKind(LookupError):
    """A notification of a kind nobody registered (a programming error)."""


@dataclass(frozen=True)
class NotificationKind:
    """A kind of notification.

    Attributes:
        slug: stable id, part of the API (clients pick the icon from it).
        label: name shown in the preferences, and the whole text of an e-mail
            or push message unless ``preview``.
        description: one line under the label, in the preferences.
        tone: default tone of its notifications.
        channels: channels besides the in-app list.
        opt_in: channels that stay off until the person turns them on.
        locked: channels the person cannot turn off (security notices).
        preview: whether title and body may leave the application. Off, the
            e-mail and the push message carry only the label and the link.
    """

    slug: str
    label: Any
    description: Any = ""
    tone: str = Tone.INFO
    channels: tuple[str, ...] = ()
    opt_in: tuple[str, ...] = ()
    locked: tuple[str, ...] = ()
    preview: bool = False

    def __post_init__(self) -> None:
        """Refuse a definition that could never work."""
        if not _SLUG.match(self.slug) or len(self.slug) > KIND_MAX:
            raise ValueError(f"Invalid notification kind: {self.slug!r}")
        if self.tone not in Tone.values:
            raise ValueError(f"{self.slug}: unknown tone {self.tone!r}")
        if unknown := set(self.channels) - set(Channel.values):
            raise ValueError(f"{self.slug}: unknown channels {sorted(unknown)}")
        if stray := {*self.opt_in, *self.locked} - set(self.channels):
            raise ValueError(f"{self.slug}: not in its channels {sorted(stray)}")
        if both := set(self.opt_in) & set(self.locked):
            raise ValueError(f"{self.slug}: opt-in and locked {sorted(both)}")


_kinds: dict[str, NotificationKind] = {}


def register_kind(kind: NotificationKind) -> NotificationKind:
    """Register ``kind``; the same slug again replaces it. Return it."""
    _kinds[kind.slug] = kind
    return kind


def get_kind(slug: str) -> NotificationKind:
    """Return the kind ``slug`` or raise :class:`UnknownKind`."""
    try:
        return _kinds[str(slug)]
    except KeyError:
        raise UnknownKind(f"Notification kind not registered: {slug!r}") from None


def all_kinds() -> list[NotificationKind]:
    """Return every kind, in the order they were registered."""
    return list(_kinds.values())
