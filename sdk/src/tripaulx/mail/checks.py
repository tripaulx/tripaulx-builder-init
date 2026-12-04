"""System checks of :mod:`tripaulx.mail`."""

from __future__ import annotations

from typing import Any

from django.core.checks import CheckMessage, Error

from .services.brand import settings_problems


def brand_settings(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Refuse an e-mail colour or logo size that cannot go into a style."""
    return [
        Error(problem, obj="TRIPAULX", id="tripaulx.E004")
        for problem in settings_problems()
    ]
