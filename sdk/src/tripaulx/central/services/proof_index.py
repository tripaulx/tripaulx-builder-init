"""Recompute the e-mail index of every proof from the account it points at.

A proof keeps only the global index of the address (no copy to decrypt), so
after the global pepper changes its index is rebuilt from the account's
current e-mail, decrypted inside the account's own workspace. Run by
``reindex_personal_data --global`` right after the deploy that changes the
pepper: proofs are matched by the current index only.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django_tenants.utils import schema_context

from tripaulx.vault.services.personal_data import workspace_schemas

from ..models import EmailProof
from .emails import email_index


def _pk(value: str) -> Any:
    try:
        return get_user_model()._meta.pk.to_python(value)
    except ValidationError:
        return None


def _current_indexes(schema: str, user_ids: set[str]) -> dict[str, str]:
    """Map each user id of ``schema`` to the index of its current e-mail."""
    pks = [pk for pk in (_pk(value) for value in user_ids) if pk is not None]
    with schema_context(schema):
        users = get_user_model()._base_manager.filter(pk__in=pks)
        return {str(user.pk): email_index(user.email) for user in users}


def reindex_proofs() -> int:
    """Rewrite stale proof indexes; return how many proofs changed."""
    by_schema: dict[str, set[str]] = defaultdict(set)
    for schema, user_id in EmailProof.objects.values_list(
        "workspace_schema", "user_id"
    ):
        by_schema[schema].add(user_id)
    live = set(workspace_schemas())
    changed = 0
    for schema, user_ids in by_schema.items():
        if schema not in live:
            continue
        for user_id, index in _current_indexes(schema, user_ids).items():
            if index:
                changed += (
                    EmailProof.objects.filter(workspace_schema=schema, user_id=user_id)
                    .exclude(email_index=index)
                    .update(email_index=index)
                )
    return changed
