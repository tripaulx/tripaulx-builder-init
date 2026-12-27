"""E-mail: a signal by default, a preview when the kind says so."""

from unittest.mock import patch

from django.core import mail
from django.test import override_settings
import pytest

from tripaulx.notifications.services import mark_read
from tripaulx.notifications.tasks import send_email

from .helpers import PUSH, NotificationTestCase


class EmailTests(NotificationTestCase):
    def send(self, note):
        return send_email.func(str(note.pk), schema=self.tenant.schema_name)

    def test_without_preview_only_the_label_and_the_link_leave(self):
        self.notify("message", "Jane wrote", body="My phone is 555", url="/chat/1")
        (email,) = mail.outbox
        assert email.to == ["ana@example.com"]
        assert email.subject == "Acme · New message"
        html = email.alternatives[0][0]
        for text in (email.subject, email.body, html):
            assert "Jane" not in text and "555" not in text
        host = self.tenant.get_primary_domain().domain
        assert f"https://{host}/chat/1" in email.body
        assert f"https://{host}/chat/1" in html

    def test_with_preview_the_text_goes_escaped(self):
        self.notify("order", "Order\n<b>7</b>", body="On its way")
        (email,) = mail.outbox
        assert email.subject == "Acme · Order <b>7</b>"
        assert "On its way" in email.body
        assert "<b>7</b>" not in email.alternatives[0][0]

    def test_it_is_sent_once_and_never_after_being_read(self):
        note = self.notify("order", "Order 7")
        assert self.send(note) is False
        assert len(mail.outbox) == 1
        other = self.notify("order", "Order 8", channels=())
        mark_read(self.user)
        assert self.send(other) is False
        assert len(mail.outbox) == 1

    def test_a_failure_leaves_it_to_be_sent_again(self):
        note = self.notify("order", "Order 7", channels=())
        target = "tripaulx.notifications.tasks.email.send_templated_mail"
        with patch(target, side_effect=OSError), pytest.raises(OSError):
            self.send(note)
        assert self.send(note) is True

    def test_links_follow_the_configured_front_end(self):
        options = {
            **PUSH,
            "NOTIFICATIONS_BASE_URL": "https://app.example.com/",
            "NOTIFICATIONS_PREFERENCES_PATH": "/settings",
        }
        with override_settings(TRIPAULX=options):
            self.notify("order", "Order 7", url="/orders/7")
        assert "https://app.example.com/orders/7" in mail.outbox[0].body
        assert "https://app.example.com/settings" in mail.outbox[0].body
