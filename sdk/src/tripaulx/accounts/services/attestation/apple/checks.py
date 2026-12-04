"""The two App Attest checks, as pure functions (no database, no settings).

Apple's steps ("Validating apps that connect to your server"):

- **attestation** (once per key): the chain ends at Apple's root; the nonce
  in the credential certificate is ``sha256(authData ‖ clientDataHash)``;
  the key id is the SHA-256 of the certificate's public key and the
  credential id; the RP ID hash is the SHA-256 of the App ID; the counter is
  0; the AAGUID names the environment;
- **assertion** (every use): the key signed ``sha256(authenticatorData ‖
  clientDataHash)``; the RP ID hash is the App ID's; the counter grew.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
import hashlib

import cbor2
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from . import authdata, chain
from .errors import AppAttestError

AAGUID = {
    "production": b"appattest" + b"\x00" * 7,
    "development": b"appattestdevelop",
}


@dataclass(frozen=True)
class Attested:
    """A key Apple vouched for: its SPKI (DER) and the App ID it belongs to."""

    public_key: bytes
    app_id: str


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def _app_id(rp_id_hash: bytes, app_ids: Iterable[str]) -> str:
    """Return the App ID whose hash is ``rp_id_hash``."""
    for app_id in app_ids:
        if _sha256(app_id.encode()) == rp_id_hash:
            return app_id
    raise AppAttestError("not one of this project's apps")


def _cbor(raw: bytes) -> dict:
    """Decode a CBOR map."""
    try:
        found = cbor2.loads(raw)
    except Exception as exc:  # noqa: BLE001 - any decoding failure is a refusal
        raise AppAttestError("unreadable CBOR") from exc
    if not isinstance(found, dict):
        raise AppAttestError("CBOR is not a map")
    return found


def attestation(
    raw: bytes,
    *,
    key_id: bytes,
    client_data_hash: bytes,
    app_ids: Iterable[str],
    environment: str,
    now: datetime | None = None,
) -> Attested:
    """Check an attestation object; return the attested key."""
    data = _cbor(raw)
    statement = data.get("attStmt") or {}
    auth_data = data.get("authData")
    if data.get("fmt") != "apple-appattest" or not isinstance(auth_data, bytes):
        raise AppAttestError("not an App Attest attestation")
    leaf = chain.verify(list(statement.get("x5c") or []), now)
    if chain.nonce_of(leaf) != _sha256(auth_data + client_data_hash):
        raise AppAttestError("nonce mismatch")
    point = leaf.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    parsed = authdata.parse(auth_data)
    if _sha256(point) != key_id or parsed.credential_id != key_id:
        raise AppAttestError("key id mismatch")
    app_id = _app_id(parsed.rp_id_hash, app_ids)
    if parsed.counter != 0:
        raise AppAttestError("counter is not zero")
    if parsed.aaguid != AAGUID.get(environment):
        raise AppAttestError("wrong environment")
    spki = leaf.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return Attested(public_key=spki, app_id=app_id)


def assertion(
    raw: bytes,
    *,
    public_key: bytes,
    client_data_hash: bytes,
    app_id: str,
    previous: int,
) -> int:
    """Check an assertion of the key; return its counter."""
    data = _cbor(raw)
    signature, auth_data = data.get("signature"), data.get("authenticatorData")
    if not isinstance(signature, bytes) or not isinstance(auth_data, bytes):
        raise AppAttestError("not an App Attest assertion")
    key = serialization.load_der_public_key(public_key)
    if not isinstance(key, ec.EllipticCurvePublicKey):
        raise AppAttestError("not an EC key")
    nonce = _sha256(auth_data + client_data_hash)
    try:
        key.verify(signature, nonce, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature as exc:
        raise AppAttestError("bad signature") from exc
    parsed = authdata.parse(auth_data)
    _app_id(parsed.rp_id_hash, [app_id])
    if parsed.counter <= previous:
        raise AppAttestError("counter did not grow")
    return parsed.counter
