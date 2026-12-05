"""Content-Security-Policy of the project's pages, with Django's native CSP.

Add ``django.middleware.csp.ContentSecurityPolicyMiddleware`` (the SDK
middleware list has it) and ``django.template.context_processors.csp``, then::

    SECURE_CSP = content_security_policy()

Scripts run only from this origin or with the per-request nonce (``{% vite_entry
%}``, JSON-LD and ``{% vite_hmr %}`` add it), never inline without it. Inline
styles stay allowed because component libraries inject ``<style>`` tags. A view
that sets its own header (the SPA page, a strict sign page) keeps it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from django.utils.csp import CSP

#: Base policy: same origin, nonce for scripts, no plugins, no framing.
BASE_POLICY: dict[str, list[str]] = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:", "blob:"],
    "font-src": [CSP.SELF, "data:"],
    "connect-src": [CSP.SELF],
    "frame-src": [CSP.NONE],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}


def content_security_policy(
    extra: Mapping[str, Iterable[str]] | None = None, *, dev_server: str = ""
) -> dict[str, list[str]]:
    """Return ``SECURE_CSP``: the base policy plus ``extra`` sources.

    Args:
        extra: more sources per directive, e.g. ``{"img-src": ["https://cdn.
            example.com"]}`` or an analytics origin in ``script-src``.
        dev_server: Vite's dev server origin (``http://localhost:5173``) in
            development: scripts, styles and its hot-reload websocket.
    """
    policy = {name: list(sources) for name, sources in BASE_POLICY.items()}
    for name, sources in (extra or {}).items():
        current = policy.setdefault(name, [])
        current.extend(source for source in sources if source not in current)
    if dev_server:
        origin = dev_server.rstrip("/")
        socket = origin.replace("http://", "ws://").replace("https://", "wss://")
        for name, sources in (
            ("script-src", [origin]),
            ("style-src", [origin]),
            ("connect-src", [origin, socket]),
            ("img-src", [origin]),
            ("font-src", [origin]),
        ):
            policy[name].extend(
                source for source in sources if source not in policy[name]
            )
    return policy


#: Where drf-spectacular loads Swagger UI from (its SWAGGER_UI_DIST default).
SWAGGER_UI_ORIGIN = "https://cdn.jsdelivr.net"


def swagger_ui_policy(origin: str = SWAGGER_UI_ORIGIN) -> dict[str, list[str]]:
    """Return the policy of the API docs page (Swagger UI from ``origin``).

    Use it with ``SpectacularSwaggerSplitView``, whose start script comes from
    this origin, so no inline script is needed::

        from django.views.decorators.csp import csp_override

        docs = csp_override(swagger_ui_policy())(
            SpectacularSwaggerSplitView.as_view(url_name="api-schema")
        )
    """
    return content_security_policy(
        {"script-src": [origin], "style-src": [origin], "img-src": [origin]}
    )
