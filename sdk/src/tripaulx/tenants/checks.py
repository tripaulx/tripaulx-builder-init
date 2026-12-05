"""System checks of :mod:`tripaulx.tenants`."""

from __future__ import annotations

from typing import Any

from django.core.checks import CheckMessage, Error, Warning

from .conf import app_settings
from .services import routing
from .services.domains import public_domains


def _fixed_domains() -> list[str]:
    """Return ``BOOTSTRAP_DOMAINS`` normalized, without empty entries."""
    hosts = (str(host).strip().lower() for host in app_settings.BOOTSTRAP_DOMAINS)
    return [host for host in hosts if host]


def bootstrap_domains(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Check that ``BOOTSTRAP_DOMAINS`` can reach the bootstrap workspace."""
    fixed = _fixed_domains()
    if not fixed:
        return []
    public = set(public_domains())
    found: list[CheckMessage] = [
        Error(
            f"TRIPAULX['BOOTSTRAP_DOMAINS'] lists {host!r}, which the public "
            "schema already serves.",
            hint="Move BASE_DOMAIN (or APP_HOST/PUBLIC_DOMAINS) to another host, "
            "e.g. platform.example.com, to leave the apex to the workspace.",
            obj="TRIPAULX",
            id="tripaulx.E006",
        )
        for host in fixed
        if host in public
    ]
    if not app_settings.BOOTSTRAP_WORKSPACE:
        found.append(_warning("BOOTSTRAP_WORKSPACE is empty, so it is not used."))
    if routing.mode() == routing.SUBDOMAIN:
        found.append(_warning("subdomain mode builds links from <slug>.<BASE_DOMAIN>."))
    if routing.mode() == routing.PATH:
        found.append(_warning("path mode creates no domain, so it is not used."))
    return found


def _warning(reason: str) -> Warning:
    """Return a warning about ``BOOTSTRAP_DOMAINS`` with the shared hint."""
    return Warning(
        f"TRIPAULX['BOOTSTRAP_DOMAINS'] is set but {reason}",
        hint="Set BOOTSTRAP_WORKSPACE and WORKSPACE_ROUTING='both'.",
        obj="TRIPAULX",
        id="tripaulx.W004",
    )
