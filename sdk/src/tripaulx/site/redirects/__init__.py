"""The 301 map of the old site, per workspace.

:func:`lookup` answers a 404'd path from the database through the cache;
:mod:`.importer` loads a CSV; :class:`.middleware.LegacyRedirectMiddleware`
redirects.
"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

from django.core.cache import cache
from django.db.models import F
from django.utils import timezone

from ..conf import app_settings
from ..seo.registry import current_schema

_MISS = ""


def normalize(value: str) -> str:
    """Return the lookup key of a URL or path: ``/path`` or ``/path?query``.

    The host and scheme are dropped, the path is lower case with a leading
    slash and no trailing slash (``/`` stays), and the query is kept as is.
    """
    parts = urlsplit((value or "").strip())
    path = parts.path.lower() or "/"
    if not path.startswith("/"):
        path = f"/{path}"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return f"{path}?{parts.query}" if parts.query else path


def _cache_key(source: str) -> str:
    """Return the cache key of a source in the current schema."""
    return f"tpsdk-site:redirect:{current_schema()}:{source}"


def forget(source: str) -> None:
    """Drop the cached lookup of ``source`` (after a change)."""
    cache.delete(_cache_key(normalize(source)))


def _find(source: str) -> tuple[str, bool] | None:
    """Return ``(target, permanent)`` of a normalised source, cached."""
    from ..models import Redirect

    key = _cache_key(source)
    cached = cache.get(key)
    if cached is not None:
        return tuple(cached) if cached != _MISS else None  # type: ignore[return-value]
    row = Redirect.objects.filter(source=source).values_list("target", "permanent")
    found = row.first()
    cache.set(
        key, list(found) if found else _MISS, app_settings.REDIRECTS_CACHE_SECONDS
    )
    return found


def lookup(path: str, query: str = "") -> tuple[str, bool] | None:
    """Return ``(target, permanent)`` for a request path, or ``None``.

    An exact ``path?query`` entry wins; otherwise the path alone matches, and
    the request's query (campaign tags, say) is carried over when the target
    has none.
    """
    base = normalize(path)
    if query and (found := _find(f"{base}?{query}")):
        return found
    found = _find(base)
    if found and query and "?" not in found[0]:
        return f"{found[0]}?{query}", found[1]
    return found


def record_hit(path: str, query: str = "", when: datetime | None = None) -> None:
    """Count a use of the redirect (best effort; never blocks the redirect)."""
    from ..models import Redirect

    base = normalize(path)
    sources = [f"{base}?{query}", base] if query else [base]
    for source in sources:
        updated = Redirect.objects.filter(source=source).update(
            hits=F("hits") + 1, last_hit_at=when or timezone.now()
        )
        if updated:
            return
