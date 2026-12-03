"""The schemas a personal-data job visits: public first, then each workspace."""

from __future__ import annotations

from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_model,
    schema_context,
)

from ...pii.scope import PLATFORM
from .specs import PUBLIC, TENANT


def workspace_schemas() -> list[str]:
    """Return the schema of every workspace (the public schema excluded)."""
    public = get_public_schema_name()
    with schema_context(public):
        names = get_tenant_model().objects.exclude(schema_name=public)
        return list(names.order_by("schema_name").values_list("schema_name", flat=True))


def plan(schemas: list[str] | None = None) -> list[tuple[str, str]]:
    """Return ``(schema, where)`` pairs; ``None`` means every schema.

    ``where`` is ``public`` for the public schema, ``tenant`` otherwise. The
    platform scope (``@platform``, the vault name of the public schema's key)
    is the public schema: ``--schema @platform`` visits it.
    """
    public = get_public_schema_name()
    names = [public, *workspace_schemas()] if schemas is None else list(schemas)
    names = [public if name == PLATFORM else name for name in names]
    names = list(dict.fromkeys(names))
    return [(name, PUBLIC if name == public else TENANT) for name in names]
