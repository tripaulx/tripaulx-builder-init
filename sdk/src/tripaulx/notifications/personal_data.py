"""Retention of the notifications (workspace schemas).

See :mod:`tripaulx.vault.services.personal_data.specs`.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from tripaulx.vault.services.personal_data.specs import TENANT, Purge, delete_rows

from .conf import app_settings
from .models import Notification


def purge_old_notifications(now: datetime, dry_run: bool) -> int:
    """Notifications older than the retention days, read or not."""
    days = int(app_settings.NOTIFICATIONS_RETENTION_DAYS or 0)
    if days <= 0:
        return 0
    old = Notification.all_objects.filter(created_at__lt=now - timedelta(days=days))
    return delete_rows(old, dry_run)


PURGES = (Purge("notifications.old", TENANT, purge_old_notifications),)
