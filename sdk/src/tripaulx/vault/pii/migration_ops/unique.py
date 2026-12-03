"""Refuse a backfill that would break a unique blind index.

Before the backfill, two rows may hold e-mails that differ only by case: the
old column allowed it, the index (which normalizes) does not. Every unique
constraint that covers a blind index is checked on the *computed* indexes
before anything is written, and a clash aborts with schema, model and **ids
only** (never the values).

A constraint ``condition`` is applied without its terms on the index columns:
those only say "indexed" (``email_index <> ''``), and an empty computed index
is skipped anyway.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from ..fields import BlindIndexField, blind_index_fields


class PersonalDataConflict(Exception):
    """Two rows would share a unique blind index; merge them by hand first."""


def _without(condition: Any, names: set[str]) -> models.Q | None:
    """Return ``condition`` without the terms on the columns in ``names``."""
    if condition is None:
        return None
    if not isinstance(condition, models.Q):
        field = condition[0].split("__", 1)[0]
        return None if field in names else models.Q(condition)
    kept = [_without(child, names) for child in condition.children]
    kept = [child for child in kept if child is not None]
    if not kept:
        return None
    query = models.Q(*kept, _connector=condition.connector)
    return ~query if condition.negated else query


def _unique_sets(model: Any) -> list[tuple[tuple[str, ...], Any]]:
    """Return (fields, condition) of each unique rule that covers an index."""
    indexed = {f.name for f in blind_index_fields(model)}
    rules = [((f.name,), None) for f in blind_index_fields(model) if f.unique]
    for constraint in model._meta.constraints:
        if not isinstance(constraint, models.UniqueConstraint):
            continue
        fields = tuple(constraint.fields)
        if indexed.intersection(fields):
            rules.append((fields, _without(constraint.condition, indexed)))
    return rules


def _key(model: Any, row: Any, fields: tuple[str, ...]) -> tuple[Any, ...] | None:
    """Return the compared values (indexes recomputed); None if unindexed."""
    values = []
    for name in fields:
        field = model._meta.get_field(name)
        if isinstance(field, BlindIndexField):
            value = field.compute(row)
            if not value:
                return None
        else:
            value = getattr(row, field.attname)
        values.append(value)
    return tuple(values)


def check_unique(model: Any, schema: str = "") -> None:
    """Raise :class:`PersonalDataConflict` if a unique index would repeat."""
    from .rows import batches

    for fields, condition in _unique_sets(model):
        rows = model._base_manager.all()
        if condition is not None:
            rows = rows.filter(condition)
        seen: dict[tuple[Any, ...], list[Any]] = {}
        for page in batches(rows):
            for row in page:
                key = _key(model, row, fields)
                if key is not None:
                    seen.setdefault(key, []).append(row.pk)
        clashes = [pks for pks in seen.values() if len(pks) > 1]
        if clashes:
            raise PersonalDataConflict(
                f"{schema or '?'}: {model._meta.label} rows {clashes} share one "
                f"{', '.join(fields)}. Merge them, then run the migration again."
            )
