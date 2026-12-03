"""Encrypt what is still clear, check what is left, re-encrypt after a rotation.

The same row walkers as the data migrations
(:mod:`tripaulx.vault.pii.migration_ops`), over every model with personal
data of a schema, plus the index-only columns declared by the apps and the
admin history. ``encrypt_personal_data --pending`` runs :func:`encrypt` right
after ``migrate_schemas``: rows written in clear by containers of the
previous release during a rolling deploy are encrypted at once.
"""

from __future__ import annotations

from django.apps import apps
from django_tenants.utils import schema_context

from ...pii.migration_ops import (
    copy_into_index,
    count_pending,
    encrypt_rows,
    pending_copies,
    reencrypt_rows,
)
from . import admin_log, registry
from .specs import PUBLIC

Counts = dict[str, int]


def _index_only(where: str) -> list[tuple[str, object, str, str]]:
    if where != PUBLIC:
        return []
    found = []
    for spec in registry.index_only():
        model = apps.get_model(spec.model)
        found.append(
            (f"{model._meta.label}.{spec.source}", model, spec.source, spec.target)
        )
    return found


def encrypt(schema: str, where: str) -> Counts:
    """Encrypt clear values and fill indexes in ``schema``; counts per model."""
    counts: Counts = {}
    with schema_context(schema):
        for label, model, source, target in _index_only(where):
            counts[label] = copy_into_index(model, source, target)
        models = registry.personal_models(where)
        for model in models:
            counts[model._meta.label] = encrypt_rows(model, schema)
        counts["admin.LogEntry"] = admin_log.scrub(models)
    return {label: count for label, count in counts.items() if count}


def check(schema: str, where: str) -> Counts:
    """Count what :func:`encrypt` or a reindex would still change in ``schema``."""
    counts: Counts = {}
    with schema_context(schema):
        for label, model, source, _target in _index_only(where):
            counts[f"{label} (clear)"] = pending_copies(model, source)
        models = registry.personal_models(where)
        for model in models:
            for kind, count in count_pending(model).items():
                counts[f"{model._meta.label} ({kind})"] = count
        counts["admin.LogEntry (clear)"] = admin_log.pending_entries(models)
    return {label: count for label, count in counts.items() if count}


def reencrypt(schema: str, where: str) -> Counts:
    """Write every personal value of ``schema`` again with the active key."""
    with schema_context(schema):
        counts = {
            model._meta.label: reencrypt_rows(model)
            for model in registry.personal_models(where)
        }
    return {label: count for label, count in counts.items() if count}
