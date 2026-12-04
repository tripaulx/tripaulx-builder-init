"""The attestation of a native sign-in, as ``ATTESTATION_MODE`` says.

It runs where every native session is born
(:func:`~..sessions.issue.open_session`), so no sign-in path escapes it:
password and second factor, passkey, entry pass, registration, invitation,
signup.

- ``off``: nothing is read (the default; projects without apps never notice);
- ``report``: the evidence is checked and the outcome recorded on the session
  (``attestation``: ``passed``, ``failed`` or ``missing``); a failure sends
  ``attestation_failed`` and is logged, and the sign-in goes on. Use it to
  measure before enforcing (simulators and rooted test phones fail);
- ``enforce``: no evidence answers 403 ``attestation_required``, a failed
  one 403 ``attestation_failed``. A verifier that raises fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

from ...conf import app_settings
from ...models.auth_session import NATIVE
from ...signals import attestation_failed
from ..sessions.client import ClientInfo
from . import challenge, verifiers
from .errors import AttestationFailed, AttestationRequired
from .evidence import parse
from .verifiers import Verdict

logger = logging.getLogger(__name__)
OFF, REPORT, ENFORCE = "off", "report", "enforce"
PASSED, FAILED, MISSING = "passed", "failed", "missing"


@dataclass(frozen=True)
class Outcome:
    """What to record on the session, and the App Attest key proven (if any)."""

    result: str = ""
    key_id: str = ""


def mode() -> str:
    """Return the configured mode (anything unknown counts as ``enforce``)."""
    found = str(app_settings.ATTESTATION_MODE or OFF).lower()
    return found if found in (OFF, REPORT) else ENFORCE


def _verdict(client: ClientInfo) -> Verdict:
    """Spend the challenge and ask the platform's verifier."""
    evidence = parse(client.attestation)
    if evidence is None:
        return Verdict(False, MISSING)
    if not challenge.consume(evidence.challenge, client):
        return Verdict(False, "challenge")
    try:
        verifier = verifiers.load(str(client.client_kind))
        if verifier is None:
            return Verdict(False, "no_verifier")
        return verifier.verify(evidence, client=client)
    except Exception:  # noqa: BLE001 - a broken verifier never lets anyone in
        logger.exception("The attestation verifier failed.")
        return Verdict(False, "error")


def check(client: ClientInfo) -> Outcome:
    """Check the sign-in of ``client``; raise in ``enforce`` when it fails."""
    current = mode()
    if current == OFF or client.channel != NATIVE:
        return Outcome()
    verdict = _verdict(client)
    if verdict.ok:
        return Outcome(PASSED, verdict.key_id)
    result = MISSING if verdict.reason == MISSING else FAILED
    logger.warning(
        "App attestation %s (%s) for a %s sign-in.",
        result,
        verdict.reason,
        client.client_kind,
    )
    attestation_failed.send(
        sender=ClientInfo,
        platform=str(client.client_kind),
        reason=verdict.reason,
        enforced=current == ENFORCE,
    )
    if current == ENFORCE:
        raise AttestationRequired() if result == MISSING else AttestationFailed()
    return Outcome(result)
