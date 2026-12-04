"""The project's native apps: derived origins, the two files, the check."""

from django.test import override_settings

from tripaulx.core import mobile
from tripaulx.core.checks import mobile_apps_valid

TEAM_APP = "ABCDE12345.com.example.app"
#: A certificate fingerprint of bytes 0..31, and their base64url (no padding).
PRINT = ":".join(f"{byte:02X}" for byte in range(32))
ENCODED = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"
HASH = f"android:apk-key-hash:{ENCODED}"
ANDROID = {"package_name": "com.example.app", "sha256_cert_fingerprints": [PRINT]}
BOTH = {"MOBILE_APPS": {"ios": [TEAM_APP], "android": [ANDROID]}}


def test_apk_key_hash_is_base64url_of_the_certificate_hash():
    assert mobile.apk_key_hash_origin(PRINT) == HASH
    assert mobile.apk_key_hash_origin(PRINT.lower()) == HASH


@override_settings(TRIPAULX=BOTH)
def test_native_origins_of_both_platforms():
    assert mobile.native_origins("example.com") == ["https://example.com", HASH]


@override_settings(TRIPAULX={"MOBILE_APPS": {"android": [ANDROID]}})
def test_android_only_does_not_accept_the_https_origin():
    assert mobile.native_origins("example.com") == [HASH]


def test_without_apps_no_native_origin_and_no_files():
    assert mobile.native_origins("example.com") == []
    assert mobile.apple_app_site_association() is None
    assert mobile.asset_links() is None
    assert mobile_apps_valid() == []


@override_settings(TRIPAULX=BOTH)
def test_the_apple_file_lists_links_and_web_credentials():
    assert mobile.apple_app_site_association() == {
        "applinks": {
            "details": [
                {
                    "appIDs": [TEAM_APP],
                    "components": [
                        {"/": "/accept-invitation"},
                        {"/": "/w/*/accept-invitation"},
                    ],
                }
            ]
        },
        "webcredentials": {"apps": [TEAM_APP]},
    }


@override_settings(TRIPAULX=BOTH)
def test_the_android_file_shares_links_and_login_credentials():
    [statement] = mobile.asset_links()
    assert statement["relation"] == [
        "delegate_permission/common.handle_all_urls",
        "delegate_permission/common.get_login_creds",
    ]
    assert statement["target"] == {
        "namespace": "android_app",
        "package_name": "com.example.app",
        "sha256_cert_fingerprints": [PRINT],
    }


@override_settings(
    TRIPAULX={
        "MOBILE_APPS": {
            "ios": ["com.example.app"],
            "android": [
                {"package_name": "example", "sha256_cert_fingerprints": ["AB:CD"]},
                {"package_name": "com.example.other"},
            ],
        }
    }
)
def test_the_check_names_each_malformed_value():
    found = [message.msg for message in mobile_apps_valid()]
    assert {message.id for message in mobile_apps_valid()} == {"tripaulx.E005"}
    assert len(found) == 4
    assert any("Team ID" in text for text in found)
    assert any("'AB:CD'" in text for text in found)
    assert any("lists no certificate" in text for text in found)


@override_settings(TRIPAULX={"MOBILE_APPS": {"ios": [TEAM_APP], "web": []}})
def test_the_check_refuses_unknown_platforms():
    assert [message.id for message in mobile_apps_valid()] == ["tripaulx.E005"]
