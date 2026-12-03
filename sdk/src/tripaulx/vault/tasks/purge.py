"""Retention of personal data as a ``django.tasks`` task (schedule it daily)."""

from __future__ import annotations

from django.tasks import task

from ..services import personal_data


@task()
def purge_personal_data() -> dict[str, int]:
    """Run every retention rule in every schema; return the total per schema."""
    totals: dict[str, int] = {}
    for schema, where in personal_data.plan():
        totals[schema] = sum(personal_data.purge(schema, where).values())
    return totals
