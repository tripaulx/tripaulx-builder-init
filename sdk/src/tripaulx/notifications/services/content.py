"""What leaves the application by e-mail or push: a signal, or a preview."""

from __future__ import annotations

from typing import NamedTuple

from ..models import Notification
from .kinds import UnknownKind, get_kind


class Outside(NamedTuple):
    """The text of a notification outside the application."""

    title: str
    body: str


def outside(note: Notification) -> Outside | None:
    """Return the text to send, or ``None`` when the kind no longer exists.

    Without ``preview`` only the label of the kind leaves: a title may name a
    person, and lock screens and mailboxes are read by others.
    """
    try:
        kind = get_kind(note.kind)
    except UnknownKind:
        return None
    if kind.preview:
        return Outside(note.title, note.body)
    return Outside(str(kind.label), "")
