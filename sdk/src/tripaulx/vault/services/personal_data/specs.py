"""What an app declares about its personal data, in ``<app>/personal_data.py``.

An app may define, at module level:

- ``INDEX_ONLY``: :class:`IndexOnly` columns of the public schema that keep a
  global index only (the clear value is copied into it, then emptied);
- ``PURGES``: :class:`Purge` rules of retention, run by
  ``purge_personal_data``;
- ``REINDEX``: :class:`Reindex` steps run by ``reindex_personal_data`` on top
  of the generic one, for indexes that cannot be recomputed from an
  encrypted copy of their own row (e.g. e-mail proofs, from the user).

Models with personal fields need no declaration: they are found by their
fields (:func:`.registry.personal_models`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

#: Where a rule runs: the public schema, every workspace schema, or both.
PUBLIC = "public"
TENANT = "tenant"
BOTH = "both"


@dataclass(frozen=True)
class IndexOnly:
    """A clear column replaced by its global blind index (public schema)."""

    model: str
    source: str = "email"
    target: str = "email_index"


@dataclass(frozen=True)
class Purge:
    """A retention rule: ``run(now, dry_run)`` returns the rows it touches."""

    name: str
    where: str
    run: Callable[[datetime, bool], int]


@dataclass(frozen=True)
class Reindex:
    """An extra reindex step: ``run()`` returns the rows it changed."""

    name: str
    where: str
    run: Callable[[], int]


def delete_rows(queryset: Any, dry_run: bool) -> int:
    """Delete the rows of ``queryset`` (hard delete); return how many."""
    if dry_run:
        return int(queryset.count())
    deleted, _per_model = queryset.delete()
    return int(deleted)


def clear_fields(queryset: Any, values: dict[str, Any], dry_run: bool) -> int:
    """Set ``values`` on the rows of ``queryset``; return how many."""
    if dry_run:
        return int(queryset.count())
    return int(queryset.update(**values))
