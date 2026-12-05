"""Render a public page of the current site from inside, without HTTP.

``/llms-full.txt`` uses it to get the HTML a visitor would see and pass it to
the Markdown converter. The inner request is anonymous, on the same host and
URLconf as the outer one, and marked ``agent_markdown`` so every section is
rendered on the server. A page that fails is logged and skipped.
"""

from __future__ import annotations

from importlib import import_module
import logging

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest
from django.test import RequestFactory
from django.urls import resolve
from django.utils import translation

from .markdown import MarkdownPage, html_to_markdown

logger = logging.getLogger(__name__)


def _inner_request(request: HttpRequest, path: str, language: str) -> HttpRequest:
    """Return an anonymous GET of ``path`` on the outer request's site."""
    inner = RequestFactory().get(
        path,
        HTTP_HOST=request.get_host(),
        HTTP_ACCEPT="text/html",
        HTTP_ACCEPT_LANGUAGE=language,
        secure=request.is_secure(),
    )
    inner.urlconf = getattr(request, "urlconf", None)
    inner.tenant = getattr(request, "tenant", None)
    inner.user = AnonymousUser()
    inner.session = import_module(settings.SESSION_ENGINE).SessionStore()
    inner.LANGUAGE_CODE = language
    inner.agent_markdown = True
    return inner


def render_markdown(
    request: HttpRequest, path: str, language: str | None = None
) -> MarkdownPage | None:
    """Return the Markdown of the page at ``path``, or ``None`` if not 200 HTML."""
    language = language or translation.get_language() or settings.LANGUAGE_CODE
    inner = _inner_request(request, path, language)
    try:
        match = resolve(path, urlconf=inner.urlconf)
        inner.resolver_match = match
        with translation.override(language):
            response = match.func(inner, *match.args, **match.kwargs)
            if hasattr(response, "render") and not getattr(response, "is_rendered", 1):
                response.render()
    except Exception:  # noqa: BLE001 - one broken page never breaks the file
        logger.exception("Could not render %s for llms-full.txt", path)
        return None
    content_type = response.get("Content-Type", "")
    if response.status_code != 200 or not content_type.startswith("text/html"):
        logger.warning("%s answered %s for llms-full.txt", path, response.status_code)
        return None
    html = response.content.decode(response.charset or "utf-8", errors="replace")
    return html_to_markdown(html, inner.build_absolute_uri(path))
