"""Retention of the backlog's personal data (workspace schemas).

See :mod:`tripaulx.vault.services.personal_data.specs`. Requests themselves
belong to the workspace and are never purged here.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from tripaulx.vault.services.personal_data.specs import TENANT, Purge, delete_rows

from .conf import app_settings
from .models import NoticeEmail


def purge_pending_notice_emails(now: datetime, dry_run: bool) -> int:
    """Outside addresses never confirmed within the retention days."""
    days = app_settings.BACKLOG_PENDING_NOTICE_RETENTION_DAYS
    old = NoticeEmail.objects.filter(
        confirmed_at__isnull=True, created_at__lt=now - timedelta(days=days)
    )
    return delete_rows(old, dry_run)


PURGES = (Purge("backlog.pending_notice_emails", TENANT, purge_pending_notice_emails),)
