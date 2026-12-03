"""Retention of AI personal data.

- Usage content (workspace schemas): the workspace's own days, through
  :func:`tripaulx.ai.services.retention.purge_content` (also run by
  ``ai_purge_content``).
- Agent runs in the database task queue (public schema): finished rows go
  after ``AI_TASK_RESULT_RETENTION_HOURS``, with their sealed arguments,
  result and traceback.

See :mod:`tripaulx.vault.services.personal_data.specs`.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.apps import apps

from tripaulx.vault.services.personal_data.specs import (
    PUBLIC,
    TENANT,
    Purge,
    delete_rows,
)

from .conf import app_settings
from .models import AIEvent, AISettings
from .services import retention


def purge_ai_content(now: datetime, dry_run: bool) -> int:
    """Clear the content of events older than ``AISettings.retention_days``."""
    if not dry_run:
        return retention.purge_content(now=now)
    days = AISettings.load().retention_days
    if not days:
        return 0
    old = AIEvent.objects.filter(
        created_at__lt=now - timedelta(days=days), content_purged_at__isnull=True
    )
    return int(old.count())


def purge_task_results(now: datetime, dry_run: bool) -> int:
    """Delete finished agent-run rows of the database queue, after the hours."""
    hours = app_settings.AI_TASK_RESULT_RETENTION_HOURS
    if not hours or not apps.is_installed("django_tasks_db"):
        return 0
    from django_tasks_db.models import DBTaskResult

    from .tasks.run import FINISHED, run_agent

    old = DBTaskResult.objects.filter(
        task_path=run_agent.module_path,
        status__in=FINISHED,
        finished_at__lt=now - timedelta(hours=hours),
    )
    return delete_rows(old, dry_run)


PURGES = (
    Purge("ai.content", TENANT, purge_ai_content),
    Purge("ai.task_results", PUBLIC, purge_task_results),
)
