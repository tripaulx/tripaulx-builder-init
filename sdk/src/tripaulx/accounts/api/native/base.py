"""``NativeMixin``: what makes a view a native route.

Before authentication, permissions and throttles, in this order:

1. ``NATIVE_API_ENABLED`` off: 404 ``not_found``;
2. a browser (``Origin``, of any value, or any ``Sec-Fetch-*`` header): 403
   ``browser_not_allowed``. Browsers send them on every request and no
   script can remove them; native HTTP stacks send neither;
3. no valid ``X-Installation-Id``: 400 ``installation_id_required``;
4. an app older than ``NATIVE_MIN_VERSIONS`` allows for its platform: 426
   ``client_update_required`` (with ``min_version``);
5. a malformed ``X-Device-Key``: 400 ``device_key_invalid``.

Then the request carries its native ``ClientInfo``, which the services read:
no refresh cookie is read or set, the central session comes from its header
only, and sessions record the app's kind and installation. A cookie that a
view still tried to set is dropped (and logged: it is a bug).
"""

from __future__ import annotations

import logging
from typing import Any

from django.http import Http404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ...conf import app_settings
from ...services import sessions
from ...services.errors import BrowserNotAllowed
from ...services.sessions import device_keys, versions
from .throttling import InstallationRateThrottle

logger = logging.getLogger(__name__)

#: Headers only browsers send (forbidden header names: scripts cannot drop them).
BROWSER_HEADERS = (
    "Origin",
    "Sec-Fetch-Site",
    "Sec-Fetch-Mode",
    "Sec-Fetch-Dest",
    "Sec-Fetch-User",
)


def enabled() -> bool:
    """Whether the native API answers at all."""
    return bool(app_settings.NATIVE_API_ENABLED)


def refuse_browsers(request: Any) -> None:
    """Raise :class:`BrowserNotAllowed` when a browser sent the request."""
    if any(name in request.headers for name in BROWSER_HEADERS):
        raise BrowserNotAllowed()


class NativeMixin:
    """Put it first in the bases of a view to serve native apps."""

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        """Run the native checks, then the view's own."""
        if not enabled():
            raise Http404
        refuse_browsers(request)
        client = sessions.native_client(request)
        versions.check(client)
        if client.device_key:
            device_keys.parse(client.device_key)
        sessions.mark(request, client)
        super().initial(request, *args, **kwargs)  # type: ignore[misc]

    def get_throttles(self) -> list[Any]:
        """Return the view's throttles plus the per-installation bucket."""
        found = list(super().get_throttles())  # type: ignore[misc]
        return [*found, InstallationRateThrottle()]

    def get_authenticate_header(self, request: Request) -> str:
        """Keep refused credentials a 401, also on anonymous routes."""
        found = super().get_authenticate_header(request)  # type: ignore[misc]
        return str(found or f'{jwt_settings.AUTH_HEADER_TYPES[0]} realm="api"')

    def finalize_response(
        self, request: Request, response: Response, *args: Any, **kwargs: Any
    ) -> Response:
        """Never answer a native app with a cookie."""
        response = super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc]
        if response.cookies:
            logger.error("A native route tried to set a cookie; it was dropped.")
            response.cookies.clear()
        return response
