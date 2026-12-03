"""Walk the rows of one model: encrypt, decrypt, re-encrypt, reindex, check.

Every walk goes by ascending primary key in batches of :data:`BATCH`, each
batch in its own transaction. Inside a non-atomic migration (the data
migrations are) a failure keeps the batches already written; running again
resumes, since only rows still pending are selected.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from django.db import models, transaction

from ..fields import PersonalTextField, blind_index_fields
from .unique import check_unique

BATCH = 500


def personal_fields(model: Any) -> list[PersonalTextField]:
    """Return the encrypted fields of ``model``."""
    return [f for f in model._meta.concrete_fields if isinstance(f, PersonalTextField)]


def batches(queryset: Any, size: int = BATCH) -> Iterator[list[Any]]:
    """Yield lists of rows by ascending primary key (resumable, bounded)."""
    last = None
    while True:
        page = queryset.order_by("pk")
        if last is not None:
            page = page.filter(pk__gt=last)
        rows = list(page[:size])
        if not rows:
            return
        yield rows
        last = rows[-1].pk


def write_rows(model: Any, rows: list[Any], names: list[str]) -> int:
    """Save ``names`` of ``rows`` in one transaction; return how many."""
    if rows and names:
        with transaction.atomic():
            model._base_manager.bulk_update(rows, names)
    return len(rows)


def _filled(source: str) -> models.Q:
    return ~models.Q(**{source: ""}) & models.Q(**{f"{source}__isnull": False})


def clear_query(model: Any) -> models.Q:
    """Rows holding a personal value not encrypted yet."""
    query = models.Q()
    for field in personal_fields(model):
        query |= models.Q(**{f"{field.name}__is_clear": True})
    return query


def unindexed_query(model: Any) -> models.Q:
    """Rows whose index is empty while its source is not."""
    query = models.Q()
    for field in blind_index_fields(model):
        query |= models.Q(**{field.name: ""}) & _filled(field.source)
    return query


def encrypt_rows(model: Any, schema: str = "") -> int:
    """Encrypt clear values and fill missing indexes; return rows written."""
    fields, indexes = personal_fields(model), blind_index_fields(model)
    if not fields:
        return 0
    pending = model._base_manager.filter(clear_query(model) | unindexed_query(model))
    if not pending.exists():
        return 0
    check_unique(model, schema)
    names = [f.name for f in fields] + [f.name for f in indexes]
    written = 0
    for rows in batches(pending):
        for row in rows:
            for field in indexes:
                setattr(row, field.attname, field.compute(row))
        written += write_rows(model, rows, names)
    return written


def reencrypt_rows(model: Any) -> int:
    """Write every personal value again, under the active key version."""
    fields = personal_fields(model)
    if not fields:
        return 0
    query = models.Q()
    for field in fields:
        query |= _filled(field.name)
    written = 0
    for rows in batches(model._base_manager.filter(query)):
        written += write_rows(model, rows, [f.name for f in fields])
    return written


def stale_rows(model: Any, rows: list[Any]) -> list[Any]:
    """Return the rows whose stored index differs from the recomputed one."""
    indexes = blind_index_fields(model)
    changed = []
    for row in rows:
        fresh = {f.attname: f.compute(row) for f in indexes}
        if any(getattr(row, name) != value for name, value in fresh.items()):
            for name, value in fresh.items():
                setattr(row, name, value)
            changed.append(row)
    return changed


def reindex_rows(model: Any) -> int:
    """Recompute every blind index (after a pepper change); return rows changed."""
    indexes = blind_index_fields(model)
    if not indexes:
        return 0
    names = [f.name for f in indexes]
    written = 0
    for rows in batches(model._base_manager.all()):
        written += write_rows(model, stale_rows(model, rows), names)
    return written


def count_pending(model: Any) -> dict[str, int]:
    """Count clear values, missing indexes and stale indexes of ``model``."""
    manager = model._base_manager
    counts = {"clear": 0, "unindexed": 0, "stale": 0}
    if personal_fields(model):
        counts["clear"] = manager.filter(clear_query(model)).count()
    if blind_index_fields(model):
        counts["unindexed"] = manager.filter(unindexed_query(model)).count()
        changed = sum(len(stale_rows(model, rows)) for rows in batches(manager.all()))
        # An unindexed row is also "changed"; count it once, as unindexed.
        counts["stale"] = max(changed - counts["unindexed"], 0)
    return counts
