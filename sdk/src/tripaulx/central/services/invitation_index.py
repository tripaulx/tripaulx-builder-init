"""Keep :class:`~..models.PendingInvitation` in step with the invitations.

The accounts app sends ``invitation_issued`` and ``invitation_closed`` inside
the transaction that stores or closes an invitation, in the workspace
schema. The public table is reachable from there (``public`` is on the search
path), so the row is written or removed in that same transaction: an
invitation rolled back leaves no row, and a row never outlives a commit that
closed its invitation.

Rows are only written in informative mode (in link mode the e-mailed link is
the way in). :func:`reindex_invitations` rebuilds them from the pending
invitations of every workspace: run by ``reindex_personal_data --global``
after the global pepper changes, and once when a project switches to
informative mode, so invitations sent before are listed too.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import connection, transaction
from django.utils import timezone
from django_tenants.utils import get_public_schema_name, schema_context, schema_exists

from tripaulx.accounts.services import invitations
from tripaulx.vault.services.personal_data import workspace_schemas

from ..models import PendingInvitation
from .emails import email_index

logger = logging.getLogger(__name__)


def _write(schema: str, invitation: Any) -> None:
    PendingInvitation.objects.update_or_create(
        workspace_schema=schema,
        invitation_id=str(invitation.pk),
        defaults={
            "email_index": email_index(invitation.email),
            "expires_at": invitation.expires_at,
        },
    )


def on_issued(sender: Any, invitation: Any, **kwargs: Any) -> None:
    """Receiver of ``invitation_issued``: index the invitation's e-mail."""
    schema = connection.schema_name
    if invitations.informative() and schema != get_public_schema_name():
        _write(schema, invitation)


def on_closed(sender: Any, invitation: Any, **kwargs: Any) -> None:
    """Receiver of ``invitation_closed``: forget it (accepted or revoked)."""
    PendingInvitation.objects.filter(
        workspace_schema=connection.schema_name, invitation_id=str(invitation.pk)
    ).delete()


def _sync(schema: str) -> int:
    """Rewrite the rows of ``schema`` from its pending invitations."""
    now = timezone.now()
    with schema_context(schema):
        live = {
            str(item.pk): item
            for item in invitations.pending().filter(expires_at__gt=now)
        }
        rows = PendingInvitation.objects.filter(workspace_schema=schema)
        changed, _ = rows.exclude(invitation_id__in=live).delete()
        known = dict(rows.values_list("invitation_id", "email_index"))
        for pk, invitation in live.items():
            if known.get(pk) != email_index(invitation.email):
                _write(schema, invitation)
                changed += 1
    return int(changed)


def _sync_safely(schema: str) -> int | None:
    """Run :func:`_sync` for one schema; ``None`` when it could not.

    A schema missing from the database is never read (``schema_context``
    would fall back to the public tables). Any other failure rolls back that
    schema only (a savepoint), is logged without personal data, and the
    rebuild goes on with the next one.
    """
    if not schema_exists(schema):
        logger.warning("central: invitation index skipped a missing schema %s", schema)
        return None
    try:
        with transaction.atomic():
            return _sync(schema)
    except Exception as exc:
        logger.error(
            "central: invitation index of schema %s failed (%s)",
            schema,
            type(exc).__name__,
        )
        return None


def reindex_invitations() -> int:
    """Rebuild every row from the invitations; return how many changed.

    In link mode nothing is listed, so nothing is written. A schema that
    fails is skipped and logged; its rows stay as they were (every listing
    checks them again anyway).
    """
    if not invitations.informative():
        return 0
    schemas = set(workspace_schemas())
    stale, _ = PendingInvitation.objects.exclude(workspace_schema__in=schemas).delete()
    results = [_sync_safely(schema) for schema in sorted(schemas)]
    failed = sum(1 for result in results if result is None)
    if failed:
        logger.warning("central: invitation index skipped %d schema(s)", failed)
    return int(stale) + sum(result or 0 for result in results)
