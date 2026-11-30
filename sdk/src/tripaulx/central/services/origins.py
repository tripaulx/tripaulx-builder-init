"""Origins the central login is served from.

They come from the settings, never from the request being checked: a pass is
only accepted from a page of the product itself.
"""

from __future__ import annotations

from django.http import HttpRequest

from tripaulx.tenants.services.domains import app_host, public_domains, request_origin

from ..conf import app_settings


def central_origins(request: HttpRequest) -> set[str]:
    """Return the origins of the public hostnames plus ``CENTRAL_ORIGINS``."""
    hosts = {*public_domains(), app_host()}
    origins = {request_origin(request, host) for host in hosts}
    return origins | {str(o).rstrip("/") for o in app_settings.CENTRAL_ORIGINS}


def origin_allowed(request: HttpRequest) -> bool:
    """Whether the request comes from a page of the central login.

    Browsers send ``Origin`` on every cross-origin POST, so a page of another
    site cannot push a pass into this endpoint. A client that is not a browser
    sends no ``Origin`` and is let through: the pass itself is the secret.
    """
    origin = request.headers.get("Origin", "")
    return not origin or origin.rstrip("/") in central_origins(request)
