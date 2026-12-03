"""Retention: run the purge rules each app declares, schema by schema."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone
from django_tenants.utils import schema_context

from . import registry

Counts = dict[str, int]


def purge(
    schema: str, where: str, *, now: datetime | None = None, dry_run: bool = False
) -> Counts:
    """Run every rule of ``where`` in ``schema``; counts of rows per rule.

    With ``dry_run`` nothing changes: the counts say what would.
    """
    now = now or timezone.now()
    counts: Counts = {}
    with schema_context(schema):
        for rule in registry.purges(where):
            counts[rule.name] = rule.run(now, dry_run)
    return {name: count for name, count in counts.items() if count}
