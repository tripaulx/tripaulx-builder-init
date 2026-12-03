"""Retention of the audit trail's personal data (public schema).

See :mod:`tripaulx.vault.services.personal_data.specs`. Events are never
deleted: after the retention days their IP is emptied and, if configured,
so are the actor's e-mail and the detail. The actor's index stays, so the
trail stays attributable to an exact address without showing it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from tripaulx.vault.pii.migration_ops import BATCH
from tripaulx.vault.services.personal_data.specs import (
    PUBLIC,
    Purge,
    clear_fields,
)

from .conf import app_settings
from .models import WorkspaceEvent


def purge_audit_ips(now: datetime, dry_run: bool) -> int:
    """Empty the IP of events older than ``AUDIT_IP_RETENTION_DAYS``."""
    days = app_settings.AUDIT_IP_RETENTION_DAYS
    if not days:
        return 0
    old = WorkspaceEvent.objects.filter(
        created_at__lt=now - timedelta(days=days), ip_address__isnull=False
    )
    return clear_fields(old, {"ip_address": None}, dry_run)


def purge_audit_actors(now: datetime, dry_run: bool) -> int:
    """Empty the actor e-mail and detail older than ``AUDIT_ACTOR_RETENTION_DAYS``.

    The detail is encrypted, so whether it is already empty is read in Python.
    """
    days = app_settings.AUDIT_ACTOR_RETENTION_DAYS
    if not days:
        return 0
    old = WorkspaceEvent.objects.filter(created_at__lt=now - timedelta(days=days))
    pks = [
        event.pk
        for event in old.only("pk", "actor_email", "detail").iterator(BATCH)
        if event.actor_email or event.detail
    ]
    if not pks:
        return 0
    scrubbed = WorkspaceEvent.objects.filter(pk__in=pks)
    return clear_fields(scrubbed, {"actor_email": "", "detail": {}}, dry_run)


PURGES = (
    Purge("tenants.audit_ips", PUBLIC, purge_audit_ips),
    Purge("tenants.audit_actors", PUBLIC, purge_audit_actors),
)
