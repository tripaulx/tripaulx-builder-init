"""DRF throttles whose cache keys never hold a client's IP address.

DRF keys anonymous throttles by the client IP (``throttle_anon_<ip>``). These
classes replace the IP by a short global blind index of it
(:func:`tripaulx.vault.pii.network.ip_key`), so the cache never stores the
address. Rates, scopes and the ``X-Forwarded-For`` handling
(``NUM_PROXIES``, 1 in :func:`tripaulx.settings.rest.rest_framework`) are
DRF's own; a chain DRF passes whole is reduced to one address
(:func:`pick_address`). ``settings.rest`` points the defaults at them
and every SDK view uses them.

An authenticated client is keyed by ``<schema>:<user id>``, not DRF's bare
user id: ids repeat in every workspace schema, so "user 1" of every workspace
would otherwise share one bucket.
"""

from __future__ import annotations

from typing import Any

from rest_framework import throttling


def pick_address(ident: str, remote_addr: str | None) -> str | None:
    """Return the one address of DRF's ident to key a client by.

    DRF's ident is a single address when ``NUM_PROXIES`` is set, but the whole
    ``X-Forwarded-For`` chain (``"1.2.3.4,10.0.0.1"``) when it is ``None``.
    The last valid hop of the chain is the one the nearest proxy added; with
    no valid hop at all, ``REMOTE_ADDR``. Never a shared constant: one client
    must not fill a bucket other clients share.
    """
    from tripaulx.vault.pii.network import clean_ip

    for hop in reversed(str(ident or "").split(",")):
        address = clean_ip(hop)
        if address:
            return address
    return clean_ip(remote_addr)


class HashedIdentMixin:
    """Identify an anonymous client by a hash of its IP, never the IP."""

    def get_ident(self, request: Any) -> str:
        """Return the blind index of the address DRF would have used."""
        from tripaulx.vault.pii.network import ip_key

        ident = super().get_ident(request)  # type: ignore[misc]
        return ip_key(pick_address(ident, request.META.get("REMOTE_ADDR")))


def current_schema() -> str:
    """Return the schema of the current connection (``public`` without tenants)."""
    from django.db import connection

    return getattr(connection, "schema_name", "") or "public"


def user_ident(request: Any) -> str | None:
    """Return ``<schema>:<user id>`` of an authenticated request, else ``None``."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return None
    return f"{current_schema()}:{user.pk}"


class WorkspaceUserMixin:
    """Key an authenticated client by its workspace and id, else by hashed IP."""

    def get_cache_key(self, request: Any, view: Any) -> str:
        """Return the cache key of the client in the current scope."""
        ident = user_ident(request) or self.get_ident(request)  # type: ignore[attr-defined]
        return self.cache_format % {"scope": self.scope, "ident": ident}  # type: ignore[attr-defined]


class AnonRateThrottle(HashedIdentMixin, throttling.AnonRateThrottle):
    """``anon`` scope, keyed by the hashed IP."""


class UserRateThrottle(
    WorkspaceUserMixin, HashedIdentMixin, throttling.UserRateThrottle
):
    """``user`` scope: the workspace and user id, or the hashed IP."""


class ScopedRateThrottle(
    WorkspaceUserMixin, HashedIdentMixin, throttling.ScopedRateThrottle
):
    """The view's ``throttle_scope``: the workspace and user id, or the hashed IP."""
