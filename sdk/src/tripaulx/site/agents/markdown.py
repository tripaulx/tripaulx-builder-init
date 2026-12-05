"""The HTML of a public page as Markdown for AI agents.

Only the reading content is kept: the page's ``<main>`` (or the ``<body>``)
without scripts, styles, navigation, forms, dialogs (the cookie notice),
hidden elements and the site's header and footer (an article's own header,
the one with the ``h1``, stays). Mark any other frame of the site with
``data-agent-skip`` to leave it out. Title, canonical URL and language come
from the page's ``<head>`` and ``<html lang>``.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify

_STRIP_TAGS = (
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "iframe",
    "picture",
    "nav",
    "form",
    "button",
    "dialog",
    "aside",
)
_CHROME_TAGS = ("header", "footer")
_STRIP_SELECTORS = (
    '[aria-hidden="true"]',
    "[hidden]",
    '[role="dialog"]',
    "[data-agent-skip]",
    ".htmx-indicator",
    "#cookie-consent",
    "#cookie-banner",
)
_EMPTY_LINK = re.compile(r"^\[\s*\]\([^)]*\)\s*$\n?", flags=re.M)


@dataclass(frozen=True)
class MarkdownPage:
    """A converted page: its head metadata and its body in Markdown."""

    title: str
    url: str
    lang: str
    body: str

    def document(self) -> str:
        """Return the Markdown with a front matter (title, URL, language)."""
        front = ["---", f"title: {_quoted(self.title)}", f"url: {self.url}"]
        if self.lang:
            front.append(f"lang: {self.lang}")
        return "\n".join([*front, "---", "", self.body]).rstrip() + "\n"

    def tokens(self) -> int:
        """Return a token estimate (``len / 4``) for ``x-markdown-tokens``."""
        return max(1, len(self.document()) // 4)


def _quoted(value: str) -> str:
    """Return a double-quoted YAML scalar (titles carry ``:`` and ``|``)."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _clean(root: Tag, base_url: str) -> None:
    """Drop what is not reading content and make links absolute."""
    for node in root.find_all(_STRIP_TAGS):
        node.decompose()
    for node in root.find_all(_CHROME_TAGS):
        if not node.decomposed and node.find("h1") is None:
            node.decompose()
    for selector in _STRIP_SELECTORS:
        for node in root.select(selector):
            node.decompose()
    for link in root.find_all("a", href=True):
        link["href"] = urljoin(base_url, str(link["href"]))


def _markdown(html: str) -> str:
    """Return tidy Markdown of the cleaned HTML."""
    text = markdownify(html, heading_style="ATX", bullets="-", strip=["img"])
    text = re.sub(r"^(#{1,6}) +(.*?) *$", r"\1 \2", text, flags=re.M)
    text = re.sub(r"[ \t]+$", "", text, flags=re.M)
    text = _EMPTY_LINK.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def html_to_markdown(html: str, fallback_url: str) -> MarkdownPage:
    """Convert the HTML of a public page into a :class:`MarkdownPage`."""
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.find("link", rel="canonical")
    url = str(canonical.get("href") or "") if isinstance(canonical, Tag) else ""
    url = url or fallback_url
    title = " ".join(soup.title.get_text(" ").split()) if soup.title else ""
    lang = str(soup.html.get("lang") or "") if soup.html else ""
    root = soup.find("main") or soup.body or soup
    _clean(root, url)
    return MarkdownPage(title=title, url=url, lang=lang, body=_markdown(str(root)))
