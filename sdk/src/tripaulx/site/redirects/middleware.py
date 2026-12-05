"""Redirect the old site's URLs that now end in 404.

Only a GET or HEAD that the new site answers with 404 is looked up, so pages
that exist never pay for it, and the answer is cached per workspace.
"""

from __future__ import annotations

from collections.abc import Callable
import logging

from django.http import (
    HttpRequest,
    HttpResponse,
    HttpResponsePermanentRedirect,
    HttpResponseRedirect,
)

from . import lookup, record_hit

logger = logging.getLogger(__name__)
_SKIP = ("/api/", "/static/", "/media/")


class LegacyRedirectMiddleware:
    """Turn a 404 of an old URL into its redirect."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Keep the next handler."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Answer the request; on a 404, look the old URL up."""
        response = self.get_response(request)
        if response.status_code != 404 or request.method not in ("GET", "HEAD"):
            return response
        path = request.path_info
        if path.startswith(_SKIP):
            return response
        query = request.META.get("QUERY_STRING", "")
        try:
            found = lookup(path, query)
        except Exception:  # noqa: BLE001 - a lookup failure keeps the 404
            logger.exception("Redirect lookup failed for %s", path)
            return response
        if found is None:
            return response
        target, permanent = found
        try:
            record_hit(path, query)
        except Exception:  # noqa: BLE001 - counting never blocks the redirect
            logger.warning("Could not count a redirect hit", exc_info=True)
        redirect = HttpResponsePermanentRedirect if permanent else HttpResponseRedirect
        return redirect(target)
