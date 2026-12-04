"""A fake App Attest device: its own CA chain, keys, attestations, assertions.

The checks run for real; only the trusted root is swapped for this fake one
(patch :data:`ROOTS` with :func:`trusting`).
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
import hashlib
import json
from unittest import mock

import cbor2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tripaulx.accounts.services.attestation.apple.chain import NONCE_OID

APP_ID = "ABCDE12345.com.example.app"
ROOTS = "tripaulx.accounts.services.attestation.apple.chain.trusted_roots"
PROD_AAGUID = b"appattest" + b"\x00" * 7


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _cert(subject, key, issuer, issuer_key, *, ca, extension=None):
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    )
    if extension is not None:
        builder = builder.add_extension(extension, critical=False)
    return builder.sign(issuer_key, hashes.SHA256())


class FakeDevice:
    """One installation's App Attest key, under a fake Apple chain."""

    def __init__(self, app_id: str = APP_ID) -> None:
        """Make the fake root, intermediate and the device's key."""
        self.app_id = app_id
        self.root_key = ec.generate_private_key(ec.SECP256R1())
        self.root = _cert("Root", self.root_key, "Root", self.root_key, ca=True)
        self.ca_key = ec.generate_private_key(ec.SECP256R1())
        self.ca = _cert("CA", self.ca_key, "Root", self.root_key, ca=True)
        self.key = ec.generate_private_key(ec.SECP256R1())
        point = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.raw_id = sha256(point)
        self.key_id = b64(self.raw_id)
        self.counter = 0

    def trusting(self):
        """Patch the trusted roots to this device's fake root."""
        return mock.patch(ROOTS, return_value=[self.root])

    def attestation(self, challenge: str, *, aaguid: bytes = PROD_AAGUID) -> str:
        """Return the attestation object (base64) of the key for ``challenge``."""
        auth = (
            sha256(self.app_id.encode())
            + b"\x40"
            + (0).to_bytes(4, "big")
            + aaguid
            + len(self.raw_id).to_bytes(2, "big")
            + self.raw_id
        )
        nonce = sha256(auth + sha256(challenge.encode()))
        der = b"\x30\x24\xa1\x22\x04\x20" + nonce
        ext = x509.UnrecognizedExtension(NONCE_OID, der)
        leaf = _cert("Key", self.key, "CA", self.ca_key, ca=False, extension=ext)
        x5c = [
            cert.public_bytes(serialization.Encoding.DER) for cert in (leaf, self.ca)
        ]
        statement = {"x5c": x5c, "receipt": b""}
        body = {"fmt": "apple-appattest", "attStmt": statement, "authData": auth}
        return b64(cbor2.dumps(body))

    def assertion(self, data: bytes, counter: int | None = None) -> bytes:
        """Return the CBOR assertion of ``data`` (the counter grows by one)."""
        self.counter = self.counter + 1 if counter is None else counter
        auth = sha256(self.app_id.encode()) + b"\x00" + self.counter.to_bytes(4, "big")
        nonce = sha256(auth + sha256(data))
        signature = self.key.sign(nonce, ec.ECDSA(hashes.SHA256()))
        return cbor2.dumps({"signature": signature, "authenticatorData": auth})

    def evidence(self, challenge: str) -> str:
        """Return the ``X-Attestation`` header of a sign-in."""
        assertion = b64(self.assertion(challenge.encode()))
        body = {"challenge": challenge, "key_id": self.key_id, "assertion": assertion}
        return base64.urlsafe_b64encode(json.dumps(body).encode()).decode()


def evidence(challenge: str, **fields: str) -> str:
    """Return an ``X-Attestation`` header with any fields."""
    body = {"challenge": challenge, **fields}
    return base64.urlsafe_b64encode(json.dumps(body).encode()).decode()
