"""One registry of a site's robots.txt, sitemaps, llms.txt and public facts.

A project registers, usually in an ``AppConfig.ready()``, what each workspace
serves; ``"*"`` is the default of every schema without its own entry::

    from tripaulx.site.seo import Robots, pages_sitemap, register

    register(
        "*",
        robots=Robots(),
        sitemaps={"pages": pages_sitemap((("/", "weekly", 1.0),))},
        llms=MyLlms(),
        agent_note=lambda: "Prices change daily: read them on the page.",
    )

Handlers follow small contracts and may also be plain callables:

- robots: ``get_robots_content(request) -> str``;
- llms, llms sections and llms-full: ``get_llms_content(request) -> str``;
- sitemaps: a class built with the request, with ``get_xml() -> str`` (and
  optionally ``lastmod() -> date``).

Without a registered robots handler every schema gets the default
:class:`~tripaulx.site.seo.robots.Robots`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import logging
from typing import Any

from django.db import connection

logger = logging.getLogger(__name__)

DEFAULT = "*"
_PARTS = ("robots", "llms", "llms_full", "agent_note", "facts")
GlobalSitemaps = Mapping[str, Any] | Callable[[str], Mapping[str, Any]]


def current_schema() -> str:
    """Return the schema of the current request (``public`` outside one)."""
    return str(getattr(connection, "schema_name", "public") or "public")


class SeoRegistry:
    """Per-schema SEO handlers with a ``"*"`` default and global sitemaps."""

    def __init__(self) -> None:
        """Start empty."""
        self._entries: dict[str, dict[str, Any]] = {}
        self._global: list[GlobalSitemaps] = []

    def register(
        self,
        schema: str = DEFAULT,
        *,
        sitemaps: Mapping[str, Any] | None = None,
        llms_sections: Mapping[str, Any] | None = None,
        **parts: Any,
    ) -> None:
        """Register handlers for ``schema`` (``"*"``: every schema)."""
        unknown = set(parts) - set(_PARTS)
        if unknown:
            raise TypeError(f"unknown SEO parts: {', '.join(sorted(unknown))}")
        entry = self._entries.setdefault(schema, {"sitemaps": {}, "sections": {}})
        entry["sitemaps"].update(sitemaps or {})
        entry["sections"].update(llms_sections or {})
        entry.update(
            {name: value for name, value in parts.items() if value is not None}
        )

    def register_global(self, sitemaps: GlobalSitemaps) -> None:
        """Add sitemaps to every schema: a dict or ``(schema) -> dict``."""
        if not any(item is sitemaps for item in self._global):
            self._global.append(sitemaps)

    def clear(self) -> None:
        """Forget every registration (tests)."""
        self._entries.clear()
        self._global.clear()

    def get(self, part: str, schema: str | None = None) -> Any:
        """Return a part of ``schema``, falling back to the ``"*"`` entry."""
        schema = schema or current_schema()
        for key in (schema, DEFAULT):
            value = self._entries.get(key, {}).get(part)
            if value is not None:
                return value
        return None

    def section(self, prefix: str, schema: str | None = None) -> Any:
        """Return the llms.txt handler of a path prefix such as ``"/blog/"``."""
        schema = schema or current_schema()
        for key in (schema, DEFAULT):
            handler = self._entries.get(key, {}).get("sections", {}).get(prefix)
            if handler is not None:
                return handler
        return None

    def sitemaps(self, schema: str | None = None) -> dict[str, Any]:
        """Return the global, default and own sitemaps (own wins on a name)."""
        schema = schema or current_schema()
        merged: dict[str, Any] = {}
        for item in self._global:
            try:
                merged.update(
                    (item if isinstance(item, Mapping) else item(schema)) or {}
                )
            except Exception:  # noqa: BLE001 - one provider never breaks the index
                logger.exception("Global sitemap provider failed in %s", schema)
        merged.update(self._entries.get(DEFAULT, {}).get("sitemaps", {}))
        if schema != DEFAULT:
            merged.update(self._entries.get(schema, {}).get("sitemaps", {}))
        return merged

    def agent_note(self, schema: str | None = None) -> str:
        """Return the note that opens every Markdown page (``""`` on error)."""
        handler = self.get("agent_note", schema)
        if handler is None:
            return ""
        try:
            return str(handler() if callable(handler) else handler).strip()
        except Exception:  # noqa: BLE001 - a note never breaks the page
            logger.exception("agent_note failed in %s", schema or current_schema())
            return ""


registry = SeoRegistry()
register = registry.register
register_global = registry.register_global
