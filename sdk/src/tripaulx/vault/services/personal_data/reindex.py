"""Recompute blind indexes, e.g. after the global pepper changed.

Every model with a blind index of the schema is recomputed from its clear
(decrypted) source; the apps add steps for indexes that live without a copy
of their source (:class:`.specs.Reindex`, e.g. e-mail proofs).
"""

from __future__ import annotations

from django_tenants.utils import schema_context

from ...pii.fields import blind_index_fields
from ...pii.migration_ops import reindex_rows
from . import registry

Counts = dict[str, int]


def reindex(schema: str, where: str) -> Counts:
    """Recompute the indexes of ``schema``; counts of changed rows per model."""
    counts: Counts = {}
    with schema_context(schema):
        for model in registry.personal_models(where):
            if blind_index_fields(model):
                counts[model._meta.label] = reindex_rows(model)
        for step in registry.reindexers(where):
            counts[step.name] = step.run()
    return {label: count for label, count in counts.items() if count}
