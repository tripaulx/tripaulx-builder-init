"""App Attest checks, offline, against a fake Apple chain."""

import base64

import pytest

from tripaulx.accounts.services.attestation.apple import checks
from tripaulx.accounts.services.attestation.apple.chain import trusted_roots
from tripaulx.accounts.services.attestation.apple.errors import AppAttestError

from .attest_helpers import APP_ID, FakeDevice, sha256

CHALLENGE = "a-challenge"


def attest(device, challenge=CHALLENGE, **extra):
    raw = base64.b64decode(device.attestation(challenge, **extra.pop("make", {})))
    options = {
        "key_id": device.raw_id,
        "client_data_hash": sha256(CHALLENGE.encode()),
        "app_ids": [APP_ID],
        "environment": "production",
        **extra,
    }
    with device.trusting():
        return checks.attestation(raw, **options)


def test_the_embedded_root_is_apples():
    [root] = trusted_roots()
    assert "Apple App Attestation Root CA" in root.subject.rfc4514_string()


def test_a_genuine_attestation_gives_the_key_and_app():
    device = FakeDevice()
    found = attest(device)
    assert found.app_id == APP_ID
    assert len(found.public_key) == 91  # P-256 SubjectPublicKeyInfo


@pytest.mark.parametrize(
    "change",
    [
        {"client_data_hash": sha256(b"another challenge")},
        {"app_ids": ["ZZZZZ99999.com.other.app"]},
        {"environment": "development"},
        {"key_id": sha256(b"another key")},
    ],
)
def test_any_mismatch_is_refused(change):
    with pytest.raises(AppAttestError):
        attest(FakeDevice(), **change)


def test_a_chain_from_another_root_is_refused():
    device, stranger = FakeDevice(), FakeDevice()
    raw = base64.b64decode(device.attestation(CHALLENGE))
    with stranger.trusting(), pytest.raises(AppAttestError, match="root"):
        checks.attestation(
            raw,
            key_id=device.raw_id,
            client_data_hash=sha256(CHALLENGE.encode()),
            app_ids=[APP_ID],
            environment="production",
        )


def test_the_real_apple_root_refuses_a_fake_chain():
    device = FakeDevice()
    raw = base64.b64decode(device.attestation(CHALLENGE))
    with pytest.raises(AppAttestError):
        checks.attestation(
            raw,
            key_id=device.raw_id,
            client_data_hash=sha256(CHALLENGE.encode()),
            app_ids=[APP_ID],
            environment="production",
        )


def test_assertions_need_the_key_and_a_growing_counter():
    device = FakeDevice()
    spki = attest(device).public_key
    data = sha256(b"message")
    first = device.assertion(b"message")
    options = {"public_key": spki, "client_data_hash": data, "app_id": APP_ID}
    assert checks.assertion(first, previous=0, **options) == 1
    with pytest.raises(AppAttestError, match="counter"):
        checks.assertion(first, previous=1, **options)
    with pytest.raises(AppAttestError, match="signature"):
        checks.assertion(device.assertion(b"other"), previous=1, **options)
    other = FakeDevice().assertion(b"message", counter=5)
    with pytest.raises(AppAttestError, match="signature"):
        checks.assertion(other, previous=1, **options)
