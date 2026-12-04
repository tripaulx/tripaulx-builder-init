"""The associated-domain files of the native apps (see :mod:`..mobile`).

Answered by :class:`~tripaulx.core.middleware.TenantMiddleware` before the
tenant lookup, on every host: Apple and Google fetch them from the domain a
link or a passkey belongs to (the app host, a workspace subdomain, the parent
domain), and they must be JSON with no redirect. Without an app of that
platform in ``MOBILE_APPS`` the answer is a 404.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.http import HttpRequest, JsonResponse

from .. import mobile

#: The platforms cache the files; an hour keeps a change visible the same day.
MAX_AGE = 3600


def _answer(document: Any) -> JsonResponse:
    """Return ``document`` as JSON, or a JSON 404 when there is none."""
    if document is None:
        return JsonResponse({"detail": "Not found.", "code": "not_found"}, status=404)
    response = JsonResponse(document, safe=False)
    response["Cache-Control"] = f"public, max-age={MAX_AGE}"
    return response


def apple_app_site_association(request: HttpRequest) -> JsonResponse:
    """Answer the iOS file: universal links and shared web credentials."""
    return _answer(mobile.apple_app_site_association())


def asset_links(request: HttpRequest) -> JsonResponse:
    """Answer the Android file: App Links and shared login credentials."""
    return _answer(mobile.asset_links())


WELL_KNOWN: dict[str, Callable[[HttpRequest], JsonResponse]] = {
    mobile.AASA_PATH: apple_app_site_association,
    mobile.ASSETLINKS_PATH: asset_links,
}
