"""Device keys: a native session bound to a key that never leaves the device.

At sign-in the app may send ``X-Device-Key``:

- ``es256:<base64url>``: a P-256 public key kept in the Secure Enclave or the
  Android Keystore, as SubjectPublicKeyInfo DER (Android's ``getEncoded()``)
  or the raw uncompressed point (iOS ``SecKeyCopyExternalRepresentation``);
- ``appattest:<key id>``: an App Attest key this installation registered at
  ``attest/key/``.

Every refresh of that session must then carry ``X-Device-Proof:
<unix seconds>.<base64url>``, a signature of
``tpsdk-refresh:<unix seconds>:<sha256 hex of the refresh token>``: ECDSA
P-256 with SHA-256 (DER) for ``es256``; for ``appattest`` the assertion of
``generateAssertion(keyId, sha256(message))``. A refresh token copied off the
device is useless without the key. ``NATIVE_DEVICE_KEY = "required"``
refuses native sign-ins without a key.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import time
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from ...conf import app_settings
from ...models import AttestedKey
from ...models.auth_session import NATIVE
from ...signals import device_proof_failed
from ..attestation.errors import (
    DeviceKeyInvalid,
    DeviceKeyRequired,
    DeviceProofInvalid,
    DeviceProofRequired,
)
from ..attestation.evidence import b64decode
from .client import ClientInfo

ES256, APPATTEST = "es256", "appattest"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _public_key(raw: bytes) -> ec.EllipticCurvePublicKey:
    """Load a P-256 key from SPKI DER or an uncompressed point."""
    if len(raw) == 65 and raw[0] == 4:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    key = serialization.load_der_public_key(raw)
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != "secp256r1":
        raise ValueError("not a P-256 key")
    return key


def parse(header: str) -> str:
    """Return the stored form of ``X-Device-Key``; raise :class:`DeviceKeyInvalid`."""
    kind, _sep, value = header.partition(":")
    try:
        if kind == ES256:
            key = _public_key(b64decode(value))
            spki = key.public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            return f"{ES256}:{_b64url(spki)}"
        if kind == APPATTEST and len(b64decode(value)) == 32:
            return f"{APPATTEST}:{_b64url(b64decode(value))}"
    except (ValueError, TypeError, binascii.Error):
        pass
    raise DeviceKeyInvalid()


def bind(client: ClientInfo) -> str:
    """Return the device key a new native session is bound to (``""``: none)."""
    if client.channel != NATIVE:
        return ""
    if not client.device_key:
        if str(app_settings.NATIVE_DEVICE_KEY) == "required":
            raise DeviceKeyRequired()
        return ""
    stored = parse(client.device_key)
    kind, _sep, value = stored.partition(":")
    if kind == APPATTEST:
        key = AttestedKey.objects.filter(key_id=value).first()
        if key is None or not client.owns(key.installation):
            raise DeviceKeyInvalid()
    return stored


def message(raw_refresh: str, seconds: int) -> bytes:
    """Return what a refresh proof signs."""
    digest = hashlib.sha256(raw_refresh.encode()).hexdigest()
    return f"tpsdk-refresh:{seconds}:{digest}".encode()


def proof_problem(device_key: str, raw_refresh: str, client: ClientInfo) -> str:
    """Return why the request does not prove ``device_key`` (``""``: it does)."""
    if not client.device_proof:
        return "missing"
    stamp, _sep, signed = client.device_proof.partition(".")
    try:
        seconds = int(stamp)
        signature = b64decode(signed)
    except (ValueError, binascii.Error):
        return "malformed"
    if abs(time.time() - seconds) > int(app_settings.NATIVE_DEVICE_PROOF_SKEW):
        return "stale"
    return _check(device_key, message(raw_refresh, seconds), signature, client)


def _check(device_key: str, data: bytes, signature: bytes, client: ClientInfo) -> str:
    """Verify ``signature`` over ``data`` with the stored device key."""
    kind, _sep, value = device_key.partition(":")
    if kind == APPATTEST:
        from ..attestation.apple import AppAttestError, assert_key

        try:
            assert_key(value, _b64url(signature), data, client)
        except AppAttestError:
            return "invalid"
        return ""
    try:
        key: Any = _public_key(b64decode(value))
        key.verify(signature, data, ec.ECDSA(hashes.SHA256()))
    except (ValueError, InvalidSignature, binascii.Error):
        return "invalid"
    return ""


def refuse(session: Any, problem: str) -> None:
    """Signal a refresh without a valid proof and raise its 401."""
    device_proof_failed.send(
        sender=type(session),
        user_id=session.user_id,
        session_id=str(session.pk),
        reason=problem,
    )
    raise DeviceProofRequired() if problem == "missing" else DeviceProofInvalid()
