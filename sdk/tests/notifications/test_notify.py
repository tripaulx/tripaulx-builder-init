"""Creating notifications: once per event, checked links, active people."""

from django.core import mail
from django.db import connection
import pytest

from tripaulx.notifications.models import Notification
from tripaulx.notifications.services import UnknownKind, notify_many

from .helpers import NotificationTestCase


class NotifyTests(NotificationTestCase):
    def test_it_stores_the_tone_of_the_kind_and_what_was_given(self):
        note = self.notify("order", "Order 7", body="On its way", data={"order": 7})
        note.refresh_from_db()
        assert (note.tone, note.title, note.body) == (
            "success",
            "Order 7",
            "On its way",
        )
        assert note.data == {"order": 7} and note.read is False

    def test_title_and_body_are_encrypted_at_rest(self):
        self.notify("plain", "Jane asked something", body="Secret text")
        with connection.cursor() as cursor:
            cursor.execute("SELECT title, body FROM tpsdk_notifications_notification")
            title, body = cursor.fetchone()
        assert "Jane" not in title and "Secret" not in body

    def test_the_same_event_notifies_once(self):
        first = self.notify("order", "Order 7", key="order:7:shipped")
        again = self.notify("order", "Order 7", key="order:7:shipped")
        assert again.pk == first.pk
        assert len(mail.outbox) == 1

    def test_a_deleted_notification_does_not_come_back(self):
        self.notify("plain", "Hi", key="k").delete()
        self.notify("plain", "Hi", key="k")
        assert Notification.objects.count() == 0

    def test_two_people_may_share_a_key(self):
        other = self.make_user("bea@example.com")
        users = [self.user, other, self.user]
        assert notify_many(users, "plain", "Hi", key="k") == 2
        assert Notification.objects.count() == 2

    def test_an_unregistered_kind_is_a_programming_error(self):
        with pytest.raises(UnknownKind):
            self.notify("nope", "Hi")

    def test_an_inactive_person_is_not_notified(self):
        self.user.is_active = False
        assert self.notify("plain", "Hi") is None

    def test_dangerous_links_are_refused(self):
        for url in ("javascript:alert(1)", "//evil.example", "http://a.example", "x"):
            with pytest.raises(ValueError, match="link"):
                self.notify("plain", "Hi", url=url)
        assert self.notify("plain", "Hi", url="https://a.example/x").url

    def test_long_texts_are_cut(self):
        note = self.notify("plain", "x" * 500, body="y" * 5000)
        assert len(note.title) == 200 and len(note.body) == 1000
