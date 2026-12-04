"""The system check of the attestation settings."""

from django.test import override_settings

from tests.test_mobile_apps import ANDROID
from tripaulx.accounts.checks import attestation_settings

from .attest_helpers import APP_ID


def test_off_is_never_reported():
    assert attestation_settings() == []


@override_settings(TRIPAULX={"ATTESTATION_MODE": "report"})
def test_on_without_apps_is_reported():
    [warning] = attestation_settings()
    assert warning.id == "tripaulx.W003" and "MOBILE_APPS" in warning.msg


@override_settings(
    TRIPAULX={
        "ATTESTATION_MODE": "enforce",
        "MOBILE_APPS": {"ios": [APP_ID], "android": [ANDROID]},
    }
)
def test_android_without_credentials_is_reported():
    assert [w.msg for w in attestation_settings()] == [
        "Android attestation needs PLAY_INTEGRITY_CREDENTIALS."
    ]


@override_settings(
    TRIPAULX={
        "ATTESTATION_MODE": "enforce",
        "MOBILE_APPS": {"ios": [APP_ID]},
        "ATTESTATION_VERIFIERS": {},
    }
)
def test_a_platform_without_a_verifier_is_reported():
    assert [w.msg for w in attestation_settings()] == [
        "No attestation verifier for ios."
    ]
