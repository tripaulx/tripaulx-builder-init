"""DRF throttles whose cache keys never hold a client's IP address.

DRF keys anonymous throttles by the client IP (``throttle_anon_<ip>``). These
classes replace the IP by a short global blind index of it
(:func:`tripaulx.vault.pii.network.ip_key`), so the cache never stores the
address. Rates, scopes and the ``X-Forwarded-For`` handling
(``NUM_PROXIES``, 1 in :func:`tripaulx.settings.rest.rest_framework`) are
DRF's own; a chain DRF passes whole is reduced to one address
(:func:`pick_address`). ``settings.rest`` points the defaults at them
and every SDK view uses them.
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


class AnonRateThrottle(HashedIdentMixin, throttling.AnonRateThrottle):
    """``anon`` scope, keyed by the hashed IP."""


class UserRateThrottle(HashedIdentMixin, throttling.UserRateThrottle):
    """``user`` scope: the user id, or the hashed IP when anonymous."""


class ScopedRateThrottle(HashedIdentMixin, throttling.ScopedRateThrottle):
    """The view's ``throttle_scope``: the user id, or the hashed IP."""
