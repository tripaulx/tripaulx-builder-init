"""The verifier of each platform (``ATTESTATION_VERIFIERS``).

A verifier is any class whose instances have::

    verify(evidence: Evidence, *, client: ClientInfo) -> Verdict

It runs inside the schema of the sign-in, after the challenge was spent. The
SDK ships one for App Attest (iOS) and one for Play Integrity (Android,
extra ``tripaulx-sdk[attest-google]``); a project may point a platform at
its own (Firebase App Check, another vendor).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from django.utils.module_loading import import_string

from ...conf import app_settings
from ..sessions.client import ClientInfo
from .evidence import Evidence


@dataclass(frozen=True)
class Verdict:
    """The outcome: ``ok``, why not (``reason``), and the key it proved."""

    ok: bool
    reason: str = ""
    key_id: str = ""


class Verifier(Protocol):
    """What ``ATTESTATION_VERIFIERS`` names."""

    def verify(self, evidence: Evidence, *, client: ClientInfo) -> Verdict:
        """Check the evidence of one sign-in."""
        ...


def load(platform: str) -> Any | None:
    """Return the verifier of ``platform``, or ``None`` when there is none."""
    path = (app_settings.ATTESTATION_VERIFIERS or {}).get(platform)
    return import_string(path)() if path else None
