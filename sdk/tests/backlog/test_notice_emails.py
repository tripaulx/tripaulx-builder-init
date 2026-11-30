"""Outside addresses: the 3-digit code, its limits and who gets the notice."""

from __future__ import annotations

from datetime import timedelta
import re
from typing import Any

from django.core import mail
from django.utils import timezone

from tripaulx.backlog.models import NoticeEmail
from tripaulx.backlog.services import notice_emails

from .helpers import PASSWORD, SETTINGS, BacklogTestCase

ADDRESS = "lia@partner.example.com"


class NoticeEmailTests(BacklogTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.admin_api.post(
            f"{SETTINGS}domains/",
            {"domain": "partner.example.com", "password": PASSWORD},
            format="json",
        )

    def add(self, email: str = ADDRESS) -> Any:
        return self.admin_api.post(
            f"{SETTINGS}emails/", {"email": email}, format="json"
        )

    def sent_code(self) -> str:
        return re.search(r"\b(\d{3})\b", mail.outbox[-1].body).group(1)

    def row(self) -> NoticeEmail:
        return NoticeEmail.objects.get(email=ADDRESS)

    def confirm(self, code: str) -> Any:
        return self.admin_api.post(
            f"{SETTINGS}emails/{self.row().pk}/confirm/", {"code": code}, format="json"
        )

    def recipients_of_a_new_request(self) -> list[str]:
        mail.outbox.clear()
        self.assertEqual(self.send(self.reporter, screenshot=False).status_code, 201)
        return sorted(message.to[0] for message in mail.outbox)

    def test_address_outside_the_trusted_domains_is_refused(self):
        response = self.add("joe@elsewhere.example.org")
        self.assertEqual(response.status_code, 400)
        self.assertIn("elsewhere.example.org", response.data["detail"])

    def test_adding_sends_the_code_and_stays_pending(self):
        response = self.add("Lia@Partner.Example.com")
        self.assertEqual(response.status_code, 200)
        (email,) = mail.outbox
        self.assertEqual(email.to, [ADDRESS])
        self.assertIn("Bea", email.body)
        (entry,) = response.data["notice_emails"]
        self.assertFalse(entry["confirmed"])
        # The code is never stored in clear: only its 64-character HMAC is.
        self.assertRegex(self.row().code_hash, r"^[0-9a-f]{64}$")
        self.assertEqual(self.recipients_of_a_new_request(), ["admin@example.com"])

    def test_right_code_confirms_and_the_address_starts_receiving(self):
        self.add()
        response = self.confirm(f" {self.sent_code()} ")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["notice_emails"][0]["confirmed"])
        self.assertEqual(self.row().code_hash, "")
        self.assertEqual(
            self.recipients_of_a_new_request(), ["admin@example.com", ADDRESS]
        )
        self.assertEqual(self.add().status_code, 400)

    def test_wrong_code_counts_attempts_and_locks(self):
        self.add()
        right = self.sent_code()
        wrong = f"{(int(right) + 1) % 1000:03d}"
        response = self.confirm(wrong)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Wrong code. 4 attempts left.")
        for _ in range(4):
            self.confirm(wrong)
        self.assertEqual(self.row().attempts, 5)
        # Exhausted: not even the right code works any more.
        response = self.confirm(right)
        self.assertEqual(response.status_code, 400)
        self.assertIn("new code", response.data["detail"])
        self.assertFalse(self.row().confirmed)

    def test_expired_code_is_refused(self):
        self.add()
        code = self.sent_code()
        NoticeEmail.objects.update(
            code_expires_at=timezone.now() - timedelta(seconds=1)
        )
        response = self.confirm(code)
        self.assertEqual(response.status_code, 400)
        self.assertIn("expired", response.data["detail"])

    def test_resend_respects_the_interval_and_replaces_the_code(self):
        self.add()
        url = f"{SETTINGS}emails/{self.row().pk}/resend/"
        self.assertEqual(self.admin_api.post(url).status_code, 400)
        NoticeEmail.objects.update(
            code_sent_at=timezone.now() - notice_emails.RESEND_INTERVAL
        )
        old_hash = self.row().code_hash
        self.assertEqual(self.admin_api.post(url).status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        self.assertNotEqual(self.row().code_hash, old_hash)

    def test_malformed_code_does_not_count_an_attempt(self):
        self.add()
        self.assertEqual(self.confirm("12").status_code, 400)
        self.assertEqual(self.row().attempts, 0)

    def test_removing_the_domain_stops_a_confirmed_address(self):
        self.add()
        self.confirm(self.sent_code())
        self.admin_api.delete(f"{SETTINGS}domains/partner.example.com/")
        self.assertEqual(self.recipients_of_a_new_request(), ["admin@example.com"])

    def test_remove_and_admin_only(self):
        self.add()
        url = f"{SETTINGS}emails/{self.row().pk}/"
        self.assertEqual(self.reporter_api.delete(url).status_code, 403)
        response = self.admin_api.delete(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["notice_emails"], [])
