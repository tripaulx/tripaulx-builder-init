"""Play Integrity: Google decodes the token, the SDK judges its verdicts."""

import time
from unittest import mock

from django.test import override_settings
import pytest

from tests.test_mobile_apps import ANDROID, ENCODED
from tripaulx.accounts.services.attestation import Evidence
from tripaulx.accounts.services.attestation.google import (
    PlayIntegrityVerifier,
    judge,
)
from tripaulx.accounts.services.sessions.client import ClientInfo
from tripaulx.core import mobile

DECODE = "tripaulx.accounts.services.attestation.google.decode_token"
OPTIONS = {"MOBILE_APPS": {"android": [ANDROID]}}


def payload(**changes):
    found = {
        "requestDetails": {
            "requestPackageName": "com.example.app",
            "requestHash": "the-challenge",
            "timestampMillis": str(int(time.time() * 1000)),
        },
        "appIntegrity": {
            "appRecognitionVerdict": "PLAY_RECOGNIZED",
            "packageName": "com.example.app",
            "certificateSha256Digest": [ENCODED],
        },
        "deviceIntegrity": {"deviceRecognitionVerdict": ["MEETS_DEVICE_INTEGRITY"]},
    }
    for path, value in changes.items():
        section, key = path.split(".")
        found[section][key] = value
    return found


@override_settings(TRIPAULX=OPTIONS)
def test_a_genuine_verdict_passes():
    [app] = mobile.android_apps()
    assert judge(payload(), app, "the-challenge") == ""
    classic = payload(**{"requestDetails.requestHash": None})
    classic["requestDetails"]["nonce"] = "the-challenge"
    assert judge(classic, app, "the-challenge") == ""


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"requestDetails.requestPackageName": "com.other"}, "package"),
        ({"requestDetails.requestHash": "another"}, "challenge"),
        ({"requestDetails.timestampMillis": "1000"}, "stale"),
        (
            {"appIntegrity.appRecognitionVerdict": "UNRECOGNIZED_VERSION"},
            "app_not_recognized",
        ),
        ({"appIntegrity.certificateSha256Digest": ["c29tZXRoaW5n"]}, "certificate"),
        (
            {"deviceIntegrity.deviceRecognitionVerdict": ["MEETS_BASIC_INTEGRITY"]},
            "device",
        ),
        ({"deviceIntegrity.deviceRecognitionVerdict": []}, "device"),
    ],
)
@override_settings(TRIPAULX=OPTIONS)
def test_each_bad_verdict_is_named(change, reason):
    [app] = mobile.android_apps()
    assert judge(payload(**change), app, "the-challenge") == reason


@override_settings(TRIPAULX=OPTIONS)
def test_the_verifier_asks_google_for_the_projects_package():
    evidence = Evidence(challenge="the-challenge", token="tok")
    with mock.patch(DECODE, return_value=payload()) as decoded:
        verdict = PlayIntegrityVerifier().verify(evidence, client=ClientInfo())
    assert verdict.ok
    decoded.assert_called_once_with("com.example.app", "tok")
    missing = PlayIntegrityVerifier().verify(
        Evidence(challenge="x"), client=ClientInfo()
    )
    assert (missing.ok, missing.reason) == (False, "missing_token")
