"""System checks of :mod:`tripaulx.site`: sources and the manifest stay private."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Error, Warning

from .conf import app_settings

#: Files that reveal the TypeScript sources when published.
SOURCE_SUFFIXES = (".map", ".ts", ".tsx", ".jsx")
_SKIP = {"node_modules", ".git"}


def _static_folders() -> list[Path]:
    """Return the project's own folders that ``collectstatic`` publishes.

    ``STATIC_ROOT`` is left out: it also holds third-party files, some of which
    ship their own source maps.
    """
    folders = []
    for entry in getattr(settings, "STATICFILES_DIRS", ()):
        folder = entry[1] if isinstance(entry, list | tuple) else entry
        folders.append(Path(folder).resolve())
    return folders


def _source_files(folder: Path) -> Iterator[Path]:
    """Yield the source files and source maps under ``folder``."""
    if not folder.is_dir():
        return
    for path in folder.rglob("*"):
        if path.suffix in SOURCE_SUFFIXES and not _SKIP.intersection(path.parts):
            if not path.name.endswith(".d.ts"):
                yield path


def vite_manifest(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Warn when the Vite manifest sits in a folder that gets published."""
    configured = str(app_settings.VITE_MANIFEST or "")
    if not configured:
        return []
    manifest = Path(configured).resolve()
    root = getattr(settings, "STATIC_ROOT", None)
    for folder in [*_static_folders(), *([Path(root).resolve()] if root else [])]:
        if folder == manifest.parent or folder in manifest.parents:
            return [
                Warning(
                    "VITE_MANIFEST is inside a static files folder, so it is "
                    "published with the names of the source files.",
                    hint="Let Vite write it to <outDir>/.vite/ and publish only "
                    "<outDir>/assets in STATICFILES_DIRS.",
                    id="tripaulx.W005",
                )
            ]
    return []


def sources_not_served(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Report source maps or TypeScript files that would be published.

    A source map carries the original TypeScript, comments included; one
    ``collectstatic`` without ``--ignore`` would put it on a public URL. It is
    an error in production and a warning with DEBUG on, where a development
    build may carry maps on purpose.
    """
    level, code = (Warning, "W006") if settings.DEBUG else (Error, "E007")
    for folder in _static_folders():
        found = next(_source_files(folder), None)
        if found is not None:
            return [
                level(
                    f"{found} would be published as a static file.",
                    hint="Build for production without source maps "
                    "(build.sourcemap: false) and keep the sources in static_src/.",
                    id=f"tripaulx.{code}",
                )
            ]
    return []


def preview_settings(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Fail when the pre-launch gate is on without a code to unlock it."""
    if app_settings.PREVIEW_MODE and len(str(app_settings.PREVIEW_CODE)) < 6:
        return [
            Error(
                "PREVIEW_MODE is on but PREVIEW_CODE has fewer than 6 characters.",
                hint="Set APP_PREVIEW_CODE to a code of 6 or more characters.",
                id="tripaulx.E008",
            )
        ]
    return []
