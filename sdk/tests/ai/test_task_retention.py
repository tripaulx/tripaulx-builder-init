"""Finished agent runs of the database queue have a retention rule."""

from django.utils import timezone

from tripaulx.ai import personal_data
from tripaulx.ai.conf import app_settings
from tripaulx.vault.services.personal_data.specs import PUBLIC


def test_the_rule_runs_in_public_and_keeps_24_hours_by_default():
    rules = {rule.name: rule for rule in personal_data.PURGES}
    assert rules["ai.task_results"].where == PUBLIC
    assert app_settings.AI_TASK_RESULT_RETENTION_HOURS == 24


def test_without_the_database_queue_there_is_nothing_to_purge():
    assert personal_data.purge_task_results(timezone.now(), dry_run=True) == 0
