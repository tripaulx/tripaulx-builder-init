"""The contract of a push provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Protocol

TIMEOUT = 10


class PushResult(Enum):
    """How a send ended."""

    SENT = "sent"
    #: The token is dead (app removed, token replaced): forget the device.
    GONE = "gone"
    #: Refused or unreachable; the device is kept.
    FAILED = "failed"


@dataclass(frozen=True)
class PushMessage:
    """What a phone receives (personal data: never logged)."""

    id: str
    kind: str
    title: str = field(repr=False)
    body: str = field(default="", repr=False)
    url: str = ""
    badge: int = 0

    def payload(self) -> dict[str, str]:
        """Return the custom keys the app reads when the message is opened."""
        return {"notification_id": self.id, "kind": self.kind, "url": self.url}


class PushProvider(Protocol):
    """One platform's push service."""

    def configured(self) -> bool:
        """Whether its credentials are set."""

    def send(self, device: Any, message: PushMessage) -> PushResult:
        """Send ``message`` to ``device`` (a ``PushDevice``)."""


def secret_text(raw: Any, marker: str) -> str:
    """Return a credential given as its text (has ``marker``) or as a path."""
    text = str(raw or "").strip()
    if not text or marker in text:
        # A key pasted in an env var often has "\n" written out.
        return text.replace("\\n", "\n") if marker == "-----BEGIN" else text
    return Path(text).read_text(encoding="utf-8")
