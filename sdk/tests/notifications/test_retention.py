"""Old notifications are deleted, read or not."""

from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from tripaulx.notifications.models import Notification
from tripaulx.notifications.personal_data import purge_old_notifications

from .helpers import NotificationTestCase


class RetentionTests(NotificationTestCase):
    def test_only_the_old_ones_go(self):
        old, new = self.notify("plain", "Old"), self.notify("plain", "New")
        now = timezone.now()
        Notification.objects.filter(pk=old.pk).update(
            created_at=now - timedelta(days=181)
        )
        assert purge_old_notifications(now, dry_run=True) == 1
        with override_settings(TRIPAULX={"NOTIFICATIONS_RETENTION_DAYS": 0}):
            assert purge_old_notifications(now, dry_run=False) == 0
        assert purge_old_notifications(now, dry_run=False) == 1
        assert list(Notification.all_objects.all()) == [new]
