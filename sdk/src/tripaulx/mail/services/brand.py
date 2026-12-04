"""The brand of the HTML e-mails: name, logo and accent colour.

The values come from ``TRIPAULX`` and go into inline ``style`` attributes, so
they are checked here: a colour is ``#rrggbb`` and a size is a whole number of
pixels. A bad value falls back to the default (and ``manage.py check`` fails
with ``tripaulx.E004``), never into the markup.
"""

from __future__ import annotations

import re

from tripaulx.core.conf import app_settings as core_settings

from ..conf import app_settings

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
COLORS = {"EMAIL_ACCENT_COLOR": "#0f172a", "EMAIL_ACCENT_TEXT_COLOR": "#ffffff"}
SIZES = ("EMAIL_LOGO_WIDTH", "EMAIL_LOGO_HEIGHT")
MAX_SIZE = 480


def _color(name: str) -> str | None:
    value = getattr(app_settings, name)
    return value if isinstance(value, str) and HEX.match(value) else None


def _size(name: str) -> int | None:
    value = getattr(app_settings, name)
    ok = isinstance(value, int) and not isinstance(value, bool)
    return value if ok and 0 < value <= MAX_SIZE else None


def settings_problems() -> list[str]:
    """Describe every brand setting that is not usable."""
    problems = [
        f"{name} must be a colour like #1f6b4f, not {getattr(app_settings, name)!r}."
        for name in COLORS
        if _color(name) is None
    ]
    problems += [
        f"{name} must be a whole number of pixels from 1 to {MAX_SIZE}, "
        f"not {getattr(app_settings, name)!r}."
        for name in SIZES
        if _size(name) is None
    ]
    return problems


def brand_context() -> dict[str, object]:
    """Return the brand variables available to every e-mail template."""
    width = _size("EMAIL_LOGO_WIDTH") or 46
    height = _size("EMAIL_LOGO_HEIGHT") or 46
    return {
        "app_name": core_settings.APP_NAME,
        "logo_url": app_settings.EMAIL_LOGO_URL,
        "logo_width": width,
        "logo_height": height,
        "logo_rounded": width == height,
        "accent": _color("EMAIL_ACCENT_COLOR") or COLORS["EMAIL_ACCENT_COLOR"],
        "accent_text": _color("EMAIL_ACCENT_TEXT_COLOR")
        or COLORS["EMAIL_ACCENT_TEXT_COLOR"],
    }
