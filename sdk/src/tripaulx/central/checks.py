"""System checks of :mod:`tripaulx.central`."""

from __future__ import annotations

from collections import Counter
from typing import Any

from django.core.checks import CheckMessage, Error

from tripaulx.accounts.conf import app_settings as accounts_settings
from tripaulx.accounts.services import cookies

from .conf import app_settings


def cookie_names() -> dict[str, str]:
    """Return every cookie the SDK sets, by option."""
    return {
        "REFRESH_COOKIE_NAME": str(accounts_settings.REFRESH_COOKIE_NAME),
        "REFRESH_COOKIE_NAME (public schema)": cookies.public_name(),
        "CENTRAL_SESSION_COOKIE_NAME": str(app_settings.CENTRAL_SESSION_COOKIE_NAME),
        "CENTRAL_DEVICE_COOKIE_NAME": str(app_settings.CENTRAL_DEVICE_COOKIE_NAME),
        "CENTRAL_PASS_BIND_COOKIE_NAME": str(
            app_settings.CENTRAL_PASS_BIND_COOKIE_NAME
        ),
    }


def cookie_names_distinct(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Refuse two SDK cookies with the same name.

    On one hostname (path mode) a cookie of a shorter path is also sent to the
    longer ones, and the server keeps a single value per name: two cookies of
    the same name would sign one session out of the other.
    """
    names = cookie_names()
    repeated = {name for name, count in Counter(names.values()).items() if count > 1}
    if not repeated:
        return []
    options = ", ".join(key for key, name in names.items() if name in repeated)
    return [
        Error(
            f"Two cookies of the SDK share a name: {options}.",
            hint="Give each of these options its own value in TRIPAULX.",
            id="tripaulx.E001",
        )
    ]
