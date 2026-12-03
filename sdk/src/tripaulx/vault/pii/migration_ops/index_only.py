"""Turn a clear column into an index-only one: copy its global index, empty it.

For public rows that only ever need to *match* an address (central codes,
sessions, trusted browsers, e-mail proofs, entry passes): the address is
replaced by its global blind index (platform scope, global pepper) and the
old column is emptied, never dropped. Not reversible: the address cannot be
recovered from its index.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from ..index import index
from ..scope import PLATFORM_SCOPE
from .rows import batches, write_rows


def copy_into_index(
    model: Any,
    source: str = "email",
    target: str = "email_index",
    purpose: str = "email",
) -> int:
    """Fill ``target`` from the clear ``source`` (if empty), then empty ``source``.

    Returns the rows written. Rows already done (``source`` empty) are skipped,
    so running it twice changes nothing.
    """
    pending = model._base_manager.exclude(**{source: ""}).exclude(
        **{f"{source}__isnull": True}
    )
    written = 0
    for rows in batches(pending):
        for row in rows:
            if not getattr(row, target):
                value = index(getattr(row, source), purpose, PLATFORM_SCOPE)
                setattr(row, target, value)
            setattr(row, source, "")
        written += write_rows(model, rows, [source, target])
    return written


def pending_copies(model: Any, source: str = "email") -> int:
    """Count rows whose ``source`` still holds a clear value."""
    filled = ~models.Q(**{source: ""}) & models.Q(**{f"{source}__isnull": False})
    return model._base_manager.filter(filled).count()
