"""The certificates of an attestation: Apple's chain and the nonce in it.

``x5c`` holds the credential certificate, then the intermediate; the chain
must end at the Apple App Attestation Root CA (embedded below, from
https://www.apple.com/certificateauthority/Apple_App_Attestation_Root_CA.pem,
SHA-256 ``1C:B9:82:3B:…:62:42:C9:32``). The credential certificate carries
the nonce in the extension ``1.2.840.113635.100.8.2``.
"""

from __future__ import annotations

from datetime import UTC, datetime

from cryptography import x509
from cryptography.exceptions import InvalidSignature

from .errors import AppAttestError

NONCE_OID = x509.ObjectIdentifier("1.2.840.113635.100.8.2")
APPLE_ROOT_PEM = b"""-----BEGIN CERTIFICATE-----
MIICITCCAaegAwIBAgIQC/O+DvHN0uD7jG5yH2IXmDAKBggqhkjOPQQDAzBSMSYw
JAYDVQQDDB1BcHBsZSBBcHAgQXR0ZXN0YXRpb24gUm9vdCBDQTETMBEGA1UECgwK
QXBwbGUgSW5jLjETMBEGA1UECAwKQ2FsaWZvcm5pYTAeFw0yMDAzMTgxODMyNTNa
Fw00NTAzMTUwMDAwMDBaMFIxJjAkBgNVBAMMHUFwcGxlIEFwcCBBdHRlc3RhdGlv
biBSb290IENBMRMwEQYDVQQKDApBcHBsZSBJbmMuMRMwEQYDVQQIDApDYWxpZm9y
bmlhMHYwEAYHKoZIzj0CAQYFK4EEACIDYgAERTHhmLW07ATaFQIEVwTtT4dyctdh
NbJhFs/Ii2FdCgAHGbpphY3+d8qjuDngIN3WVhQUBHAoMeQ/cLiP1sOUtgjqK9au
Yen1mMEvRq9Sk3Jm5X8U62H+xTD3FE9TgS41o0IwQDAPBgNVHRMBAf8EBTADAQH/
MB0GA1UdDgQWBBSskRBTM72+aEH/pwyp5frq5eWKoTAOBgNVHQ8BAf8EBAMCAQYw
CgYIKoZIzj0EAwMDaAAwZQIwQgFGnByvsiVbpTKwSga0kP0e8EeDS4+sQmTvb7vn
53O5+FRXgeLhpJ06ysC5PrOyAjEAp5U4xDgEgllF7En3VcE3iexZZtKeYnpqtijV
oyFraWVIyd/dganmrduC1bmTBGwD
-----END CERTIFICATE-----
"""


def trusted_roots() -> list[x509.Certificate]:
    """Return the roots an App Attest chain may end at."""
    return [x509.load_pem_x509_certificate(APPLE_ROOT_PEM)]


def _current(cert: x509.Certificate, now: datetime) -> None:
    """Refuse a certificate outside its validity window."""
    if not cert.not_valid_before_utc <= now <= cert.not_valid_after_utc:
        raise AppAttestError("certificate outside its validity")


def verify(x5c: list[bytes], now: datetime | None = None) -> x509.Certificate:
    """Check the chain up to a trusted root; return the credential certificate."""
    moment = now or datetime.now(UTC)
    try:
        certs = [x509.load_der_x509_certificate(raw) for raw in x5c]
    except (TypeError, ValueError) as exc:
        raise AppAttestError("unreadable certificate") from exc
    if len(certs) < 2:
        raise AppAttestError("incomplete chain")
    for cert, issuer in zip(certs, certs[1:], strict=False):
        _current(cert, moment)
        _signed_by(cert, issuer)
    last = certs[-1]
    _current(last, moment)
    for root in trusted_roots():
        try:
            last.verify_directly_issued_by(root)
        except (ValueError, TypeError, InvalidSignature):
            continue
        return certs[0]
    raise AppAttestError("chain does not end at the App Attest root")


def _signed_by(cert: x509.Certificate, issuer: x509.Certificate) -> None:
    """Refuse ``cert`` unless ``issuer`` (a CA) signed it."""
    try:
        constraints = issuer.extensions.get_extension_for_class(x509.BasicConstraints)
        if not constraints.value.ca:
            raise AppAttestError("issuer is not a CA")
        cert.verify_directly_issued_by(issuer)
    except (ValueError, TypeError, x509.ExtensionNotFound, InvalidSignature) as exc:
        raise AppAttestError("broken chain") from exc


def nonce_of(cert: x509.Certificate) -> bytes:
    """Return the nonce the credential certificate carries.

    The extension is ``SEQUENCE { [1] EXPLICIT OCTET STRING }``.
    """
    try:
        raw = cert.extensions.get_extension_for_oid(NONCE_OID).value.value  # type: ignore[attr-defined]
    except x509.ExtensionNotFound as exc:
        raise AppAttestError("no nonce in the certificate") from exc
    for tag in (0x30, 0xA1, 0x04):
        raw = _inside(raw, tag)
    return raw


def _inside(data: bytes, tag: int) -> bytes:
    """Return the content of the DER element ``tag`` at the start of ``data``."""
    if len(data) < 2 or data[0] != tag:
        raise AppAttestError("malformed nonce extension")
    length, start = data[1], 2
    if length & 0x80:
        size = length & 0x7F
        length = int.from_bytes(data[2 : 2 + size], "big")
        start = 2 + size
    if len(data) < start + length:
        raise AppAttestError("malformed nonce extension")
    return data[start : start + length]
