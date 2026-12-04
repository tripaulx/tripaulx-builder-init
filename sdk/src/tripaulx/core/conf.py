"""Access to SDK options stored in the ``TRIPAULX`` settings dict.

Each SDK app declares its defaults with :class:`AppSettings`; projects override
any key in ``settings.TRIPAULX``. Values are read on every access so tests can
use ``override_settings(TRIPAULX={...})``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.conf import settings

SETTINGS_NAME = "TRIPAULX"


class AppSettings:
    """Attribute-style view over ``settings.TRIPAULX`` with app defaults."""

    def __init__(self, defaults: Mapping[str, Any]) -> None:
        """Store the defaults; keys are upper-case option names."""
        self._defaults = dict(defaults)

    def __getattr__(self, name: str) -> Any:
        """Return the project value for ``name`` or the app default."""
        if name.startswith("_") or name not in self._defaults:
            raise AttributeError(name)
        overrides = getattr(settings, SETTINGS_NAME, {}) or {}
        return overrides.get(name, self._defaults[name])


#: Defaults of the core app.
app_settings = AppSettings(
    {
        # Product name used in e-mails, the TOTP issuer and the passkey RP name.
        "APP_NAME": "App",
        # Fernet key (urlsafe base64, 32 bytes) for encrypted fields. Empty
        # derives a key from SECRET_KEY (development only; see core.crypto).
        "FIELD_ENCRYPTION_KEY": "",
        # Built front end served by tripaulx.core.spa (path of its index.html).
        # Empty turns the catch-all off: unknown paths answer 404 as before.
        "SPA_INDEX": "",
        # Content-Security-Policy of that page, directive -> sources. None uses
        # tripaulx.core.spa.DEFAULT_CSP; an empty dict sends no header.
        "SPA_CSP": None,
        # First path segments the catch-all never answers (the admin prefix is
        # always added): unknown API paths keep their JSON 404.
        "SPA_EXCLUDE": (
            "api",
            "i18n",
            "static",
            "media",
            "healthz",
            "readyz",
            "__mail",
            "__debug__",
            ".well-known",
        ),
        # The project's iOS and Android apps (see tripaulx.core.mobile):
        # {"ios": ["<Team ID>.<bundle id>"], "android": [{"package_name": ...,
        # "sha256_cert_fingerprints": [...]}]}. Empty: no .well-known files and
        # no native passkeys.
        "MOBILE_APPS": {},
        # Paths that open the app instead of the browser (universal links and
        # App Links), as AASA components ("*" matches any run of characters).
        "MOBILE_LINK_PATHS": ("/accept-invitation", "/w/*/accept-invitation"),
    }
)
