"""The authenticator data of App Attest (the WebAuthn layout).

``rpIdHash`` (32) · flags (1) · counter (4, big-endian) · then, in an
attestation only: AAGUID (16) · credential id length (2) · credential id.
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import AppAttestError


@dataclass(frozen=True)
class AuthData:
    """The fields App Attest checks."""

    rp_id_hash: bytes
    counter: int
    aaguid: bytes = b""
    credential_id: bytes = b""


def parse(data: bytes) -> AuthData:
    """Parse ``data``; raise :class:`AppAttestError` when it is too short."""
    if len(data) < 37:
        raise AppAttestError("authenticator data too short")
    found = AuthData(data[:32], int.from_bytes(data[33:37], "big"))
    if len(data) < 55:
        return found
    length = int.from_bytes(data[53:55], "big")
    if len(data) < 55 + length:
        raise AppAttestError("credential id cut short")
    credential_id = data[55 : 55 + length]
    return AuthData(found.rp_id_hash, found.counter, data[37:53], credential_id)
