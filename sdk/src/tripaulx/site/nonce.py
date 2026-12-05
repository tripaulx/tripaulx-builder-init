"""The CSP nonce of the current page, for tags that render ``<script>``.

Django's ``ContentSecurityPolicyMiddleware`` creates one lazily per request; the
``csp`` context processor exposes it as ``csp_nonce``. Without the middleware
there is no nonce and the attribute is left empty, which browsers ignore.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest
from django.middleware.csp import get_nonce


def for_request(request: HttpRequest | None) -> str:
    """Return the nonce of ``request``, or ``""``."""
    nonce = get_nonce(request) if request is not None else None
    # A LazyNonce is falsy until it is first read: compare with None.
    return "" if nonce is None else str(nonce)


def for_context(context: Any) -> str:
    """Return the nonce of a template context, or ``""``."""
    value = context.get("csp_nonce")
    if value is not None:
        return str(value)
    return for_request(context.get("request"))
