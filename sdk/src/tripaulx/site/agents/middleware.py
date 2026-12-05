"""Public pages as Markdown for AI agents, on the same URL as the HTML.

On every public HTML page (200 or 404) it adds ``Vary: Accept`` (one URL, two
representations: no cache may mix them) and a ``Link`` (RFC 8288) to
``/llms.txt`` and ``/sitemap.xml``. When the request asks for Markdown (see
:mod:`.negotiation`) the HTML body becomes the page's Markdown, with
``Content-Type: text/markdown`` and ``x-markdown-tokens``:

- the site's ``agent_note`` (see the SEO registry) opens every page;
- a 404 keeps its status and ends with the site's two indexes;
- the ``?mode=agent`` and ``.md`` variants are ``noindex`` and point at the
  HTML page as canonical: search engines index the page, agents read it.

Before the view, ``request.agent_markdown`` is set so templates render every
section on the server (no lazy loading that would leave only skeletons).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from urllib.parse import urljoin

from django.http import HttpRequest, HttpResponse
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext

from ..seo.registry import registry
from . import negotiation
from .markdown import html_to_markdown

LINK = (
    '</llms.txt>; rel="describedby"; type="text/plain", '
    '</sitemap.xml>; rel="sitemap"; type="application/xml"'
)


def _is_html_page(response: HttpResponse) -> bool:
    """Return whether the response is a full HTML page (200 or 404)."""
    return (
        response.status_code in (200, 404)
        and not getattr(response, "streaming", False)
        and not response.has_header("Content-Encoding")
        and response.get("Content-Type", "").startswith("text/html")
    )


def _not_found_tail(page_url: str) -> str:
    """Return the way out of a 404: the site's indexes, absolute."""
    return gettext(
        "This URL does not exist (HTTP 404). Site index for agents: "
        "%(llms)s and %(sitemap)s."
    ) % {
        "llms": f"[llms.txt]({urljoin(page_url, '/llms.txt')})",
        "sitemap": f"[sitemap.xml]({urljoin(page_url, '/sitemap.xml')})",
    }


def to_markdown(request: HttpRequest, response: HttpResponse) -> str:
    """Replace the HTML body by the page's Markdown; return the canonical URL."""
    charset = response.charset or "utf-8"
    page = html_to_markdown(
        response.content.decode(charset, errors="replace"),
        request.build_absolute_uri(request.path),
    )
    if note := registry.agent_note():
        page = replace(page, body=f"{note}\n\n{page.body}")
    document = page.document()
    if response.status_code == 404:
        document = f"{document}\n{_not_found_tail(page.url)}\n"
    response.content = document.encode("utf-8")
    response["Content-Type"] = f"{negotiation.MARKDOWN}; charset=utf-8"
    response["x-markdown-tokens"] = str(max(1, len(document) // 4))
    if response.has_header("Content-Length"):
        response["Content-Length"] = str(len(response.content))
    return page.url


class AgentMarkdownMiddleware:
    """Markdown for agents, plus ``Vary: Accept`` and ``Link`` on HTML pages."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Keep the next handler."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Serve the page as HTML or Markdown."""
        if not negotiation.applies(request):
            return self.get_response(request)
        variant = negotiation.agent_mode(request)
        if target := negotiation.markdown_suffix_target(request):
            request.path_info = target
            request.path = f"{request.META.get('SCRIPT_NAME', '')}{target}"
            variant = True
        markdown = variant or negotiation.wants_markdown(request)
        request.agent_markdown = markdown
        response = self.get_response(request)
        if not _is_html_page(response):
            return response
        patch_vary_headers(response, ("Accept",))
        if not response.has_header("Link"):
            response["Link"] = LINK
        if markdown:
            canonical = to_markdown(request, response)
            if variant:
                response["X-Robots-Tag"] = "noindex"
                response["Link"] = f'<{canonical}>; rel="canonical", {LINK}'
        return response
