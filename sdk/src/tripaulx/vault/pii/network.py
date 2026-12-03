"""IP addresses as personal data: validation and keys that hide them.

- :func:`clean_ip` validates and normalizes an address (or refuses it), so
  only real addresses are encrypted and stored.
- :func:`client_ip` reads the client address of a request.
- :func:`ip_key` turns an address into a short global blind index, for cache
  keys (rate limits, throttles): Redis never holds the address itself.
"""

from __future__ import annotations

import ipaddress
from typing import Any

from .index import index
from .scope import PLATFORM_SCOPE

#: Length of the digest used in cache keys (128 bits).
KEY_LENGTH = 32


def clean_ip(value: str | None) -> str | None:
    """Return ``value`` as a canonical IP address, or ``None`` if it is not one.

    A mask (``/32``) or an IPv6 zone (``%eth0``) is dropped; IPv6 comes back
    compressed, IPv4-mapped IPv6 as IPv4.
    """
    text = str(value or "").strip().split("/", 1)[0].split("%", 1)[0]
    if not text:
        return None
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return None
    mapped = getattr(address, "ipv4_mapped", None)
    return str(mapped or address)


def client_ip(request: Any) -> str | None:
    """Return the client IP the way DRF's throttles see it (``NUM_PROXIES``).

    With ``NUM_PROXIES = n`` the address is the n-th entry from the end of
    ``X-Forwarded-For`` (the one the nearest trusted proxy added); with 0 or
    no header, ``REMOTE_ADDR``. The first entry is never trusted: the client
    writes it, so it would let anyone pick the address that rate limits and
    the audit trail record. Anything that is not an address gives ``None``.
    """
    if request is None:
        return None
    from rest_framework.settings import api_settings

    remote = request.META.get("REMOTE_ADDR")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    proxies = api_settings.NUM_PROXIES
    if not forwarded or proxies == 0:
        return clean_ip(remote)
    hops = [hop.strip() for hop in forwarded.split(",")]
    if proxies is not None:
        return clean_ip(hops[-min(proxies, len(hops))])
    for hop in reversed(hops):
        address = clean_ip(hop)
        if address:
            return address
    return clean_ip(remote)


def ip_key(value: str | None) -> str:
    """Return a short global blind index of an address (``"unknown"`` if none)."""
    address = clean_ip(value)
    if address is None:
        return "unknown"
    return index(address, "ip", PLATFORM_SCOPE)[:KEY_LENGTH]
