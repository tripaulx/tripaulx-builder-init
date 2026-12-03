"""Per-installation throttle of the native routes.

Phones behind one carrier NAT share an IP, so the IP buckets of the native
routes stay as loose as the web's (or looser, for refresh). This bucket adds
a limit per app installation, which only ever tightens: an app that changes
its id falls back on the IP buckets. The cache key holds the blind index of
the id, never the id.
"""

from __future__ import annotations

from typing import Any

from rest_framework.throttling import SimpleRateThrottle

from ...services.sessions.client import ATTRIBUTE, ClientInfo

#: Used when a project's ``DEFAULT_THROTTLE_RATES`` leaves the scope out.
DEFAULT_RATE = "60/min"


class InstallationRateThrottle(SimpleRateThrottle):
    """``native_installation``: requests per app installation."""

    scope = "native_installation"

    def get_rate(self) -> str:
        """Return the configured rate, or the default one."""
        return str(self.THROTTLE_RATES.get(self.scope) or DEFAULT_RATE)

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        """Key by the installation's blind index (no bucket without one)."""
        client = getattr(request, ATTRIBUTE, None)
        if not isinstance(client, ClientInfo) or not client.installation:
            return None
        ident = client.installation[:32]
        return self.cache_format % {"scope": self.scope, "ident": ident}
