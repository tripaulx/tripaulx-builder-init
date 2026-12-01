"""The keys of each workspace: create, read (cached), rotate and re-wrap.

A workspace gets version 1 when it is created, or on first use. Keys are
unwrapped once per process and cached by ``(schema, version)``, but only
after the transaction that read them commits; rotating or re-wrapping clears
the cache of that workspace.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any

from django.db import IntegrityError, connection, transaction
from django.db.models import Max
from django_tenants.utils import get_public_schema_name

from .. import master
from ..models import WorkspaceKey
from .errors import VaultError

_CACHE: dict[tuple[str, int], Keys] = {}


@dataclass(frozen=True)
class Keys:
    """The unwrapped data key and pepper of one workspace version."""

    schema: str
    version: int
    data_key: bytes
    pepper: bytes


def _label(schema: str, version: int, part: str) -> str:
    return f"{schema}:{version}:{part}"


def _unwrap(row: WorkspaceKey) -> Keys:
    schema, version = row.workspace_schema, row.version
    data_key, _old = master.unwrap(row.wrapped_key, _label(schema, version, "key"))
    pepper, _old = master.unwrap(row.wrapped_pepper, _label(schema, version, "pepper"))
    return Keys(schema, version, data_key, pepper)


def _create(schema: str, version: int, pepper: bytes | None = None) -> WorkspaceKey:
    """Store a new version with a fresh data key (and the given or a new pepper)."""
    data_key = os.urandom(master.KEY_SIZE)
    pepper = pepper or os.urandom(master.KEY_SIZE)
    return WorkspaceKey.objects.create(
        workspace_schema=schema,
        version=version,
        wrapped_key=master.wrap(data_key, _label(schema, version, "key")),
        wrapped_pepper=master.wrap(pepper, _label(schema, version, "pepper")),
    )


def _check(schema: str) -> None:
    if not schema or schema == get_public_schema_name():
        raise VaultError("The public schema has no workspace key.")


def ensure(schema: str) -> WorkspaceKey:
    """Return the active key of ``schema``, creating version 1 if there is none."""
    _check(schema)
    row = WorkspaceKey.objects.filter(workspace_schema=schema, is_active=True).first()
    if row is not None:
        return row
    try:
        with transaction.atomic():
            return _create(schema, 1)
    except IntegrityError:
        found = WorkspaceKey.objects.filter(workspace_schema=schema, is_active=True)
        return found.get()


def active(schema: str) -> Keys:
    """Return the keys that encrypt new values in ``schema``."""
    return version(schema, ensure(schema).version)


def version(schema: str, number: int) -> Keys:
    """Return the keys of one version of ``schema``."""
    cached = _CACHE.get((schema, number))
    if cached is not None:
        return cached
    row = WorkspaceKey.objects.filter(workspace_schema=schema, version=number).first()
    if row is None:
        raise VaultError(f"Unknown key version {number} for this workspace.")
    keys = _unwrap(row)
    _remember(keys)
    return keys


def _remember(keys: Keys) -> None:
    """Cache ``keys`` once the row that holds them is surely committed.

    Inside a transaction the row may still be rolled back; caching it then
    would keep encrypting with a key no other process can ever read.
    """
    slot = (keys.schema, keys.version)
    if connection.in_atomic_block:
        transaction.on_commit(lambda: _CACHE.__setitem__(slot, keys))
    else:
        _CACHE[slot] = keys


def _forget(schema: str) -> None:
    for key in [key for key in _CACHE if key[0] == schema]:
        del _CACHE[key]


def rotate(schema: str) -> WorkspaceKey:
    """Add a version with a new data key; the pepper is kept.

    Blind indexes stay valid (same pepper); new values use the new key, old
    ones still decrypt with their own version.
    """
    current_row = ensure(schema)
    pepper = version(schema, current_row.version).pepper
    with transaction.atomic():
        top = WorkspaceKey.objects.filter(workspace_schema=schema).aggregate(
            top=Max("version")
        )["top"]
        row = _create(schema, int(top or 0) + 1, pepper=pepper)
        WorkspaceKey.objects.filter(workspace_schema=schema).exclude(pk=row.pk).update(
            is_active=False
        )
    _forget(schema)
    return row


def rewrap_all() -> int:
    """Wrap every stored key with the current master key; return how many moved."""
    moved = 0
    for row in WorkspaceKey.objects.all():
        schema, number = row.workspace_schema, row.version
        data_key, old_k = master.unwrap(row.wrapped_key, _label(schema, number, "key"))
        pepper, old_p = master.unwrap(
            row.wrapped_pepper, _label(schema, number, "pepper")
        )
        if old_k or old_p:
            row.wrapped_key = master.wrap(data_key, _label(schema, number, "key"))
            row.wrapped_pepper = master.wrap(pepper, _label(schema, number, "pepper"))
            row.save(update_fields=["wrapped_key", "wrapped_pepper"])
            moved += 1
    _CACHE.clear()
    return moved


def on_workspace_created(sender: Any, workspace: Any, **kwargs: Any) -> None:
    """Receiver of ``tripaulx.tenants.signals.workspace_created``."""
    ensure(workspace.schema_name)
