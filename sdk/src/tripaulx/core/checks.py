"""System checks of :mod:`tripaulx.core`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Error, Warning

from . import mobile
from .conf import app_settings


def _folders() -> list[Path]:
    """Return the folders of ``STATICFILES_DIRS`` (with or without a prefix)."""
    found = []
    for entry in getattr(settings, "STATICFILES_DIRS", ()):
        folder = entry[1] if isinstance(entry, list | tuple) else entry
        found.append(Path(folder).resolve())
    return found


def spa_index_outside_static(
    app_configs: Any = None, **kwargs: Any
) -> list[CheckMessage]:
    """Warn when ``SPA_INDEX`` would also be published as a static file.

    WhiteNoise answers static files before any view runs, so a copy of the
    page under ``STATIC_URL`` goes out without the page's
    Content-Security-Policy and can be framed. Only the assets folder of the
    build belongs in ``STATICFILES_DIRS``.
    """
    configured = str(app_settings.SPA_INDEX or "")
    if not configured:
        return []
    index = Path(configured).resolve()
    for folder in _folders():
        if index.is_relative_to(folder):
            return [
                Warning(
                    "SPA_INDEX is inside a STATICFILES_DIRS folder, so the page "
                    "is also served as a static file, without its "
                    "Content-Security-Policy.",
                    hint=(
                        "Register only the assets folder of the build, e.g. "
                        "('app/assets', <dist>/assets)."
                    ),
                    obj=str(folder),
                    id="tripaulx.W001",
                )
            ]
    return []


def mobile_apps_valid(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Refuse a ``MOBILE_APPS`` the platforms would not accept.

    A malformed app id or fingerprint would publish files that Apple and
    Google ignore, and native passkeys would fail with no clue why.
    """
    return [
        Error(
            problem,
            hint="See tripaulx.core.mobile for the expected shape.",
            id="tripaulx.E005",
        )
        for problem in mobile.problems()
    ]
