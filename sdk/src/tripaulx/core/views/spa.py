"""The page of the built front end (see :mod:`tripaulx.core.spa`)."""

from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

from .. import spa


@require_safe
def spa_index(request: HttpRequest) -> HttpResponse:
    """Answer any front-end route with ``index.html``; 404 when there is none."""
    html = spa.read_index()
    if html is None:
        raise Http404
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    policy = spa.content_security_policy(request)
    if policy:
        response["Content-Security-Policy"] = policy
    return response
