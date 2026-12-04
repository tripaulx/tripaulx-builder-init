"""The project's native apps: associated domains and their WebAuthn origins.

``MOBILE_APPS`` names the iOS and Android apps of the project::

    TRIPAULX = {
        "MOBILE_APPS": {
            "ios": ["ABCDE12345.com.example.app"],  # <Team ID>.<bundle id>
            "android": [
                {
                    "package_name": "com.example.app",
                    "sha256_cert_fingerprints": ["AB:CD:...:EF"],  # 32 bytes
                }
            ],
        },
    }

From it come the two files the platforms fetch to trust a domain
(``/.well-known/apple-app-site-association`` and ``/.well-known/assetlinks.json``,
answered by :class:`~tripaulx.core.middleware.TenantMiddleware` on every host)
and the WebAuthn origins of the apps: iOS signs ``https://<rp id>``, Android
``android:apk-key-hash:<base64url of the certificate's SHA-256>``.
"""

from __future__ import annotations

import base64
from collections.abc import Iterable
from dataclasses import dataclass
import re
from typing import Any

from .conf import app_settings

AASA_PATH = "/.well-known/apple-app-site-association"
ASSETLINKS_PATH = "/.well-known/assetlinks.json"

_APP_ID = re.compile(r"^[A-Z0-9]{10}\.[A-Za-z0-9.\-]+$")
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
_FINGERPRINT = re.compile(r"^([0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}$")


@dataclass(frozen=True)
class AndroidApp:
    """One Android app: its package and its signing certificates."""

    package_name: str
    fingerprints: tuple[str, ...]


def _config() -> dict[str, Any]:
    """Return ``MOBILE_APPS`` as a dict (empty when unset)."""
    found = app_settings.MOBILE_APPS or {}
    return found if isinstance(found, dict) else {}


def ios_app_ids() -> list[str]:
    """Return the iOS app ids (``<Team ID>.<bundle id>``)."""
    return [str(item) for item in _config().get("ios", ()) or ()]


def android_apps() -> list[AndroidApp]:
    """Return the Android apps with their certificate fingerprints."""
    found = []
    for item in _config().get("android", ()) or ():
        entry = item if isinstance(item, dict) else {}
        values = entry.get("sha256_cert_fingerprints", ()) or ()
        prints = tuple(str(value).upper() for value in values)
        found.append(AndroidApp(str(entry.get("package_name", "")), prints))
    return found


def configured() -> bool:
    """Whether the project declares at least one native app."""
    return bool(ios_app_ids() or android_apps())


def link_paths() -> list[str]:
    """Return the paths that open the app (universal links / App Links)."""
    return [str(path) for path in app_settings.MOBILE_LINK_PATHS or ()]


def apple_app_site_association() -> dict[str, Any] | None:
    """Return the AASA document, or ``None`` without an iOS app."""
    apps = ios_app_ids()
    if not apps:
        return None
    components = [{"/": path} for path in link_paths()]
    return {
        "applinks": {"details": [{"appIDs": apps, "components": components}]},
        "webcredentials": {"apps": apps},
    }


def asset_links() -> list[dict[str, Any]] | None:
    """Return the Digital Asset Links statements, or ``None`` without Android."""
    apps = android_apps()
    if not apps:
        return None
    relations = [
        "delegate_permission/common.handle_all_urls",
        "delegate_permission/common.get_login_creds",
    ]
    return [
        {
            "relation": relations,
            "target": {
                "namespace": "android_app",
                "package_name": app.package_name,
                "sha256_cert_fingerprints": list(app.fingerprints),
            },
        }
        for app in apps
    ]


def apk_key_hash_origin(fingerprint: str) -> str:
    """Return the WebAuthn origin Android signs for a certificate fingerprint."""
    raw = bytes.fromhex(fingerprint.replace(":", ""))
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"android:apk-key-hash:{encoded}"


def native_origins(rp_id: str) -> list[str]:
    """Return the origins a native app may sign for ``rp_id``.

    iOS signs ``https://<rp id>`` (the platform checked the app against the
    domain's AASA); each Android certificate signs its own. Without apps in
    ``MOBILE_APPS`` the list is empty: no native passkey is accepted.
    """
    found = [f"https://{rp_id}"] if ios_app_ids() else []
    for app in android_apps():
        found.extend(apk_key_hash_origin(item) for item in app.fingerprints)
    return list(dict.fromkeys(found))


def problems() -> Iterable[str]:
    """Yield what is wrong with ``MOBILE_APPS`` (for the system check)."""
    raw = app_settings.MOBILE_APPS or {}
    if not isinstance(raw, dict) or set(raw) - {"ios", "android"}:
        yield "MOBILE_APPS must be a dict with the keys 'ios' and/or 'android'."
        return
    for app_id in ios_app_ids():
        if not _APP_ID.match(app_id):
            yield f"iOS app id {app_id!r} is not '<Team ID>.<bundle id>'."
    for app in android_apps():
        if not _PACKAGE.match(app.package_name):
            yield f"Android package name {app.package_name!r} is not valid."
        if not app.fingerprints:
            yield f"Android app {app.package_name!r} lists no certificate."
        for item in app.fingerprints:
            if not _FINGERPRINT.match(item):
                yield f"Fingerprint {item!r} is not 32 hex bytes joined by ':'."
