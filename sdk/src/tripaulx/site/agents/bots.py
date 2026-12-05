"""Search and AI crawlers, and whether a page should render everything.

A page that loads sections lazily (HTMX ``hx-trigger="load"``, an island that
fetches on mount) shows crawlers only skeletons. The ``site`` context processor
tells the template when to render every section on the server::

    {% if site.lazy_load %}<div hx-get="..." hx-trigger="load"></div>
    {% else %}{% include "sections/listings.html" %}{% endif %}
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

#: Substrings of the User-Agent of search, AI and link-preview crawlers.
CRAWLERS = (
    "googlebot",
    "bingbot",
    "slurp",
    "duckduckbot",
    "yandexbot",
    "applebot",
    "petalbot",
    "gptbot",
    "chatgpt-user",
    "oai-searchbot",
    "perplexitybot",
    "perplexity-user",
    "claudebot",
    "claude-user",
    "google-extended",
    "bytespider",
    "facebookexternalhit",
    "meta-externalagent",
    "twitterbot",
    "linkedinbot",
    "whatsapp",
    "telegrambot",
    "slackbot",
    "discordbot",
)


def is_crawler(request: HttpRequest) -> bool:
    """Return whether the User-Agent belongs to a known crawler."""
    agent = request.headers.get("User-Agent", "").lower()
    return bool(agent) and any(name in agent for name in CRAWLERS)


def site(request: HttpRequest) -> dict[str, Any]:
    """Context processor: ``site.crawler``, ``site.agent`` and ``site.lazy_load``."""
    agent = bool(getattr(request, "agent_markdown", False))
    crawler = is_crawler(request)
    return {
        "site": {
            "crawler": crawler,
            "agent": agent,
            "lazy_load": not (agent or crawler),
        }
    }
