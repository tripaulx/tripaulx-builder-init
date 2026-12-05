"""Fixtures of the website tests: a clean SEO registry and a Vite manifest."""

from __future__ import annotations

from collections.abc import Iterator
import json
from pathlib import Path

import pytest

from tripaulx.site import vite
from tripaulx.site.seo import registry

MANIFEST = {
    "src/islands/listing.tsx": {
        "file": "assets/listing-AbCd1234.js",
        "src": "src/islands/listing.tsx",
        "isEntry": True,
        "css": ["assets/listing-EfGh5678.css"],
        "imports": ["_react-IjKl9012.js"],
    },
    "_react-IjKl9012.js": {
        "file": "assets/react-IjKl9012.js",
        "css": ["assets/tokens-MnOp3456.css"],
        "imports": ["_shared-QrSt7890.js"],
    },
    "_shared-QrSt7890.js": {"file": "assets/shared-QrSt7890.js"},
}


@pytest.fixture(autouse=True)
def _clean_registry() -> Iterator[None]:
    """Start every test with an empty SEO registry."""
    registry.clear()
    yield
    registry.clear()


@pytest.fixture
def manifest(tmp_path: Path, settings: pytest.FixtureRequest) -> Path:
    """Write a manifest outside any static folder and point the SDK at it."""
    path = tmp_path / "static_build" / ".vite" / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(MANIFEST))
    settings.TRIPAULX = {**settings.TRIPAULX, "VITE_MANIFEST": str(path)}
    vite._cache.clear()
    return path
