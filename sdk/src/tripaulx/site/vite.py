"""Resolve the files of a Vite build through its manifest.

The TypeScript sources live in ``static_src/``; ``vite build`` writes hashed
files to ``static_build/assets/`` (published under ``VITE_STATIC_PREFIX``) and
``static_build/.vite/manifest.json``, which is read here and never published.
The parsed manifest is kept per process and re-read only when the file's
``mtime`` changes (``vite build --watch`` in development; a new deploy in
production).

With DEBUG on and ``VITE_DEV_SERVER`` set, URLs point at the dev server and its
``@vite/client`` instead: hot reload, no build needed.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from django.conf import settings
from django.templatetags.static import static

from .conf import app_settings

logger = logging.getLogger(__name__)

_cache: dict[tuple[str, int], dict[str, Any]] = {}
#: Entries that are stylesheets, not scripts.
STYLE_SUFFIXES = (".css", ".scss", ".sass", ".less")


def dev_server() -> str:
    """Return the dev server origin while DEBUG is on, else ``""``."""
    if not settings.DEBUG:
        return ""
    return str(app_settings.VITE_DEV_SERVER or "").rstrip("/")


def load_manifest() -> dict[str, Any]:
    """Return the parsed manifest, or ``{}`` when it is missing or broken."""
    configured = str(app_settings.VITE_MANIFEST or "")
    if not configured:
        return {}
    path = Path(configured)
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return {}
    key = (str(path), mtime)
    if key in _cache:
        return _cache[key]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Unreadable Vite manifest at %s", path, exc_info=True)
        data = {}
    _cache.clear()
    _cache[key] = data
    return data


def _url(file: str) -> str:
    """Return the public URL of a file of the build."""
    return static(f"{app_settings.VITE_STATIC_PREFIX}{file}")


def _walk(manifest: dict[str, Any], entry: str) -> list[dict[str, Any]]:
    """Return the records of ``entry`` and of every chunk it imports, once."""
    seen: set[str] = set()
    records: list[dict[str, Any]] = []

    def visit(key: str) -> None:
        if key in seen or key not in manifest:
            return
        seen.add(key)
        records.append(manifest[key])
        for imported in manifest[key].get("imports", ()) or ():
            visit(imported)

    visit(entry)
    return records


def asset_url(entry: str) -> str:
    """Return the URL of an entry's script (``""`` when it is not built)."""
    if server := dev_server():
        return f"{server}/{entry}"
    record = load_manifest().get(entry)
    return _url(record["file"]) if record else ""


def css_urls(entry: str) -> list[str]:
    """Return the stylesheets an entry needs, shared chunks included.

    CSS imported by a shared chunk (a design system, say) belongs to that
    chunk's record, so the imports are walked too; otherwise a page whose
    entry lists no CSS of its own would render unstyled.
    """
    if dev_server():
        return []  # the dev server injects the styles itself
    found: list[str] = []
    for record in _walk(load_manifest(), entry):
        for href in record.get("css", ()) or ():
            if (url := _url(href)) not in found:
                found.append(url)
    return found


def preload_urls(entry: str) -> list[str]:
    """Return the chunks an entry imports, for ``<link rel="modulepreload">``."""
    if dev_server():
        return []
    records = _walk(load_manifest(), entry)
    return [_url(record["file"]) for record in records[1:] if record.get("file")]
