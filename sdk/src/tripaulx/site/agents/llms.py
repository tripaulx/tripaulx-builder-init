"""llms.txt and llms-full.txt (llmstxt.org) of a site.

:class:`LlmsIndex` writes the index from sections of links; its content can
come from the same services the pages use (prices, units), so the two never
diverge. :class:`LlmsFull` renders the listed pages from inside and joins their
Markdown, cached per host::

    register("*", llms=LlmsIndex(summary=..., sections=sections),
             llms_full=LlmsFull(("/", "/sobre/", "/imoveis/")))
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
import logging
import re

from django.core.cache import cache
from django.http import HttpRequest

from ..conf import app_settings, site_name
from ..seo.robots import base_url
from .render import render_markdown

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Link:
    """One line of a section: ``- [title](url): note``."""

    title: str
    path: str
    note: str = ""


#: A section: its heading and its links, or a callable returning them.
Section = tuple[str, Sequence[Link] | Callable[[HttpRequest], Sequence[Link]]]


@dataclass(frozen=True)
class LlmsIndex:
    """The ``/llms.txt`` of a site."""

    summary: str
    sections: Sequence[Section] = field(default_factory=tuple)
    details: str = ""
    title: str = ""

    def get_llms_content(self, request: HttpRequest) -> str:
        """Return the Markdown of the index."""
        origin = base_url(request)
        lines = [f"# {self.title or site_name()}", "", f"> {self.summary}"]
        if self.details:
            lines += ["", self.details.strip()]
        for heading, links in self.sections:
            items = links(request) if callable(links) else links
            if not items:
                continue
            lines += ["", f"## {heading}", ""]
            for link in items:
                url = link.path if "://" in link.path else f"{origin}{link.path}"
                note = f": {link.note}" if link.note else ""
                lines.append(f"- [{link.title}]({url}){note}")
        return "\n".join(lines) + "\n"


def _demote(markdown: str) -> str:
    """Push every heading one level down, under the page's own heading."""
    return re.sub(r"^(#{1,5}) ", r"#\1 ", markdown, flags=re.M)


class LlmsFull:
    """The ``/llms-full.txt``: the full text of the main pages."""

    def __init__(self, paths: Iterable[str], *, title: str = "") -> None:
        """Keep the pages, in reading order."""
        self.paths = tuple(paths)
        self.title = title

    def get_llms_content(self, request: HttpRequest) -> str:
        """Return the document, cached for ``LLMS_FULL_CACHE_SECONDS``."""
        key = f"tpsdk-site:llms-full:{request.get_host()}"
        try:
            cached = cache.get(key)
        except Exception:  # noqa: BLE001 - a cache outage only costs a render
            cached = None
        if cached is not None:
            return str(cached)
        document = self.build(request)
        try:
            cache.set(key, document, app_settings.LLMS_FULL_CACHE_SECONDS)
        except Exception:  # noqa: BLE001
            logger.warning("Could not cache llms-full.txt", exc_info=True)
        return document

    def build(self, request: HttpRequest) -> str:
        """Render every page and join their Markdown."""
        parts = [f"# {self.title or site_name()}"]
        for path in self.paths:
            page = render_markdown(request, path)
            if page is None:
                continue
            parts.append(
                f"## {page.title or path}\n\nURL: {page.url}\n\n{_demote(page.body)}"
            )
        return "\n\n".join(parts) + "\n"
