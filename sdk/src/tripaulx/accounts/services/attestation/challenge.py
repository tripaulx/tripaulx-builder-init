"""One-time attestation challenges, bound to the app installation.

``POST attest/challenge/`` hands one out; the evidence that quotes it
(``X-Attestation`` or ``attest/key/``) is checked once: the challenge is
popped before the check, so it is single use even when the check fails. It
lives ``ATTESTATION_CHALLENGE_TTL`` seconds in the cache (a shared one in
production) and only the installation that asked for it may use it.
"""

from __future__ import annotations

import hashlib
import secrets

from django.core.cache import cache

from ...conf import app_settings
from ..passkeys import pop_challenge
from ..sessions.client import ClientInfo

PREFIX = "tpsdk:attest:"


def _owner(client: ClientInfo) -> str:
    """Return what the challenge is bound to: a hash of the installation id."""
    return hashlib.sha256(client.installation_id.encode()).hexdigest()


def issue(client: ClientInfo) -> tuple[str, int]:
    """Return a new challenge for ``client`` and how many seconds it lives."""
    ttl = int(app_settings.ATTESTATION_CHALLENGE_TTL)
    challenge = secrets.token_urlsafe(32)
    cache.set(f"{PREFIX}{challenge}", _owner(client), ttl)
    return challenge, ttl


def consume(challenge: str, client: ClientInfo) -> bool:
    """Spend ``challenge``; ``True`` only if it was issued to ``client``."""
    if not challenge or len(challenge) > 128:
        return False
    owner = pop_challenge(f"{PREFIX}{challenge}")
    return owner is not None and secrets.compare_digest(owner, _owner(client))
