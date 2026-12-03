"""Which client a central row belongs to, and whether a request is it.

Central rows live in the public schema, so a native installation id is
indexed in the platform scope (the global pepper). A web route matches only
rows of kind ``web``; a native route only rows of its own installation (any
pepper still accepted during a rotation).
"""

from __future__ import annotations

from typing import Any

from tripaulx.accounts.models.auth_session import NATIVE, WEB, ClientKind
from tripaulx.accounts.services.sessions import client_of
from tripaulx.vault.pii.index import candidates, index

PURPOSE = "installation"
SCOPE = "platform"


def fields(request: Any) -> dict[str, str]:
    """Return ``client_kind`` and ``installation`` to store for ``request``."""
    client = client_of(request)
    if client.channel == WEB:
        return {"client_kind": ClientKind.WEB, "installation": ""}
    key = index(client.installation_id, PURPOSE, scope=SCOPE)
    return {"client_kind": client.client_kind, "installation": key}


def matches(request: Any, row: Any) -> bool:
    """Whether ``row`` (with ``client_kind``/``installation``) is this client's."""
    client = client_of(request)
    channel = WEB if row.client_kind == ClientKind.WEB else NATIVE
    if channel != client.channel:
        return False
    if channel == WEB:
        return not row.installation
    found = candidates(client.installation_id, PURPOSE, scope=SCOPE)
    return bool(row.installation) and row.installation in found


def lookup(request: Any) -> dict[str, Any]:
    """Return filter arguments for the rows of this client."""
    client = client_of(request)
    if client.channel == WEB:
        return {"client_kind": ClientKind.WEB, "installation": ""}
    keys = candidates(client.installation_id, PURPOSE, scope=SCOPE)
    return {"installation__in": keys or ["-"]}
