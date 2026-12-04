"""``PlayIntegrityVerifier``: Android sign-ins proven by a Play Integrity token.

The app requests the token with the challenge as ``requestHash`` (standard
request) or ``nonce`` (classic request) and sends it in ``X-Attestation``.
Google decodes it (``decodeIntegrityToken``, with the service account in
``PLAY_INTEGRITY_CREDENTIALS``); the verdict must name this project's app,
signed by one of its certificates (``MOBILE_APPS``), recognized by Play, on a
device whose verdict is one of ``PLAY_INTEGRITY_DEVICE_VERDICTS``, for this
challenge, and recent. Needs ``tripaulx-sdk[attest-google]`` (google-auth).
"""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

from tripaulx.core import mobile

from ...conf import app_settings
from ..sessions.client import ClientInfo
from .evidence import Evidence
from .verifiers import Verdict

SCOPE = "https://www.googleapis.com/auth/playintegrity"
URL = "https://playintegrity.googleapis.com/v1/{package}:decodeIntegrityToken"


def _credentials() -> dict[str, Any]:
    """Return the service account: the setting's JSON, or the file it names."""
    raw = str(app_settings.PLAY_INTEGRITY_CREDENTIALS or "").strip()
    if not raw:
        raise RuntimeError("PLAY_INTEGRITY_CREDENTIALS is not set.")
    text = raw if raw.startswith("{") else Path(raw).read_text(encoding="utf-8")
    return dict(json.loads(text))


def decode_token(package: str, token: str) -> dict[str, Any]:
    """Ask Google to decode ``token`` of ``package``; return its payload."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_info(
        _credentials(), scopes=[SCOPE]
    )
    response = AuthorizedSession(creds).post(
        URL.format(package=package), json={"integrity_token": token}, timeout=10
    )
    response.raise_for_status()
    return dict(response.json()["tokenPayloadExternal"])


def _digests(app: mobile.AndroidApp) -> set[str]:
    """Return the app's certificate digests as Play writes them (base64url)."""
    return {
        mobile.apk_key_hash_origin(item).rsplit(":", 1)[-1] for item in app.fingerprints
    }


def judge(payload: dict[str, Any], app: mobile.AndroidApp, challenge: str) -> str:
    """Return why ``payload`` fails for ``app`` and ``challenge``, or ``""``."""
    details = payload.get("requestDetails") or {}
    integrity = payload.get("appIntegrity") or {}
    device = payload.get("deviceIntegrity") or {}
    if details.get("requestPackageName") != app.package_name:
        return "package"
    if challenge not in (details.get("requestHash"), details.get("nonce")):
        return "challenge"
    issued = int(details.get("timestampMillis") or 0) / 1000
    if time.time() - issued > int(app_settings.PLAY_INTEGRITY_MAX_AGE):
        return "stale"
    if integrity.get("appRecognitionVerdict") != "PLAY_RECOGNIZED":
        return "app_not_recognized"
    if integrity.get("packageName") != app.package_name:
        return "package"
    listed = integrity.get("certificateSha256Digest") or ()
    signed = {str(item).rstrip("=") for item in listed}
    if not _digests(app) & signed:
        return "certificate"
    accepted = set(app_settings.PLAY_INTEGRITY_DEVICE_VERDICTS or ())
    if not accepted & set(device.get("deviceRecognitionVerdict") or ()):
        return "device"
    return ""


class PlayIntegrityVerifier:
    """The Android verifier of a sign-in."""

    def verify(self, evidence: Evidence, *, client: ClientInfo) -> Verdict:
        """Decode the token with Google and judge its verdicts."""
        if not evidence.token:
            return Verdict(False, "missing_token")
        last = "no_app"
        for app in mobile.android_apps():
            payload = decode_token(app.package_name, evidence.token)
            last = judge(payload, app, evidence.challenge)
            if not last:
                return Verdict(True)
        return Verdict(False, last)
