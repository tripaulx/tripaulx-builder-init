"""Cache policy of the static files served by WhiteNoise.

WhiteNoise answers ``/static/`` before any Django middleware, so the policy is
its ``WHITENOISE_IMMUTABLE_FILE_TEST``. Its default only knows Django's own
hashed names (``app.3f2a9c1b7d4e.js``); a Vite build names files
``main-Q9XfioxT.js``. With this test both are cached for a year as
``immutable`` (the URL changes whenever the content does), while stable names
keep WhiteNoise's short ``max-age`` so a deploy shows at once::

    WHITENOISE_IMMUTABLE_FILE_TEST = "tripaulx.site.static.immutable_file_test"
"""

from __future__ import annotations

import re

# A content hash right before the extension: "-Q9XfioxT.js" (Vite, 8 url-safe
# characters) or ".3f2a9c1b7d4e.css" (Django's manifest storage, 12 hex).
_HASHED = re.compile(
    r"(?:-[A-Za-z0-9_-]{8}|\.[0-9a-f]{12})"
    r"\.(?:js|mjs|css|woff2?|ttf|otf|eot|png|jpe?g|gif|svg|webp|avif|ico)$"
)


def immutable_file_test(path: str, url: str) -> bool:
    """Return whether ``url`` names a content-hashed file (WhiteNoise hook)."""
    return bool(_HASHED.search(url)) and not url.endswith("service-worker.js")
