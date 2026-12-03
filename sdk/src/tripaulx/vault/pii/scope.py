"""Which keys protect a personal value: the workspace's or the platform's.

=================  ==============================  ==============================
Field scope        Connection on a workspace       Connection on ``public``
=================  ==============================  ==============================
``"auto"``         workspace key + its pepper      ``@platform`` key + global pepper
``"platform"``     ``@platform`` key + global      same
=================  ==============================  ==============================

``@platform`` is the vault "schema" of public data. ``@`` is never valid in
a schema name, so it cannot collide with a workspace.
"""

from __future__ import annotations

from typing import Any

from django.db import connection as default_connection
from django_tenants.utils import get_public_schema_name

PLATFORM = "@platform"
AUTO = "auto"
PLATFORM_SCOPE = "platform"
SCOPES = (AUTO, PLATFORM_SCOPE)


def check(scope: str) -> str:
    """Return ``scope`` if known; raise ``ValueError`` otherwise."""
    if scope not in SCOPES:
        raise ValueError(f"Unknown personal data scope {scope!r}.")
    return scope


def resolve(scope: str = AUTO, connection: Any = None) -> str:
    """Return the vault schema whose key and pepper protect the value.

    ``connection`` defaults to the default database connection; its
    ``schema_name`` (set by django-tenants) decides the ``auto`` scope.
    """
    if check(scope) == PLATFORM_SCOPE:
        return PLATFORM
    schema = getattr(connection or default_connection, "schema_name", "") or ""
    if not schema or schema == get_public_schema_name():
        return PLATFORM
    return str(schema)


def is_platform(where: str) -> bool:
    """Whether ``where`` (from :func:`resolve`) is the platform scope."""
    return where == PLATFORM
