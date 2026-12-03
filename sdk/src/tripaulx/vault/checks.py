"""System checks of :mod:`tripaulx.vault`."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Error
from django.core.exceptions import ImproperlyConfigured

from .conf import app_settings
from .pii.peppers import ENV_NAME, validate_index_pepper


def index_pepper_configured(
    app_configs: Any = None, **kwargs: Any
) -> list[CheckMessage]:
    """Refuse a deploy whose global index pepper is missing or malformed.

    Without ``PII_INDEX_PEPPER`` the indexes of the public schema fall back to
    a pepper derived from ``SECRET_KEY``. In production that is silent and
    fragile: rotating ``SECRET_KEY`` or setting the pepper later breaks the
    central login until ``reindex_personal_data --global`` runs. Projects that
    upgrade the SDK without the template's ``prod.py`` get this error from
    ``check --deploy`` instead.
    """
    if settings.DEBUG:
        return []
    try:
        validate_index_pepper(
            app_settings.PII_INDEX_PEPPER, app_settings.PII_PREVIOUS_INDEX_PEPPERS
        )
    except ImproperlyConfigured as exc:
        return [
            Error(
                str(exc),
                hint=(
                    f"Generate one with `manage.py generate_pii_pepper`, set "
                    f"{ENV_NAME} on every app (web and worker) before the "
                    "deploy that migrates, and map it in TRIPAULX."
                ),
                id="tripaulx.E002",
            )
        ]
    return []
