"""The ``X-Attestation`` header: base64url of a small JSON object.

- iOS (App Attest): ``{"challenge", "key_id", "assertion"}``, the assertion
  (base64) of ``generateAssertion(key_id, sha256(challenge))`` with a key
  registered at ``attest/key/``;
- Android (Play Integrity): ``{"challenge", "token"}``, an integrity token
  requested with the challenge as ``requestHash`` (standard request) or
  ``nonce`` (classic request).
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Evidence:
    """What the app sent to prove itself."""

    challenge: str
    key_id: str = ""
    assertion: str = ""
    token: str = ""


def b64decode(value: str) -> bytes:
    """Decode base64 or base64url, with or without padding."""
    text = value.strip().replace("-", "+").replace("_", "/")
    return base64.b64decode(text + "=" * (-len(text) % 4), validate=True)


def parse(header: str) -> Evidence | None:
    """Return the evidence of ``header``, or ``None`` when absent or malformed."""
    if not header:
        return None
    try:
        data = json.loads(b64decode(header))
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("challenge"), str):
        return None
    fields = {name: data.get(name, "") for name in ("key_id", "assertion", "token")}
    if not all(isinstance(value, str) for value in fields.values()):
        return None
    return Evidence(challenge=data["challenge"], **fields)
