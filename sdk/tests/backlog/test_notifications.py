"""The e-mails are a signal: number, kind and link, never the content."""

from __future__ import annotations

from django.core import mail

from tripaulx.backlog.models import BacklogItem

from .helpers import ITEMS, BacklogTestCase

DETAILS = ("Ana Souza", "The save button", "/orders", "Orders list")


class NewItemNoticeTests(BacklogTestCase):
    def test_notice_carries_only_number_kind_and_link(self):
        self.send(self.reporter)
        item = BacklogItem.objects.get()
        (email,) = mail.outbox
        self.assertEqual(email.to, ["admin@example.com"])
        self.assertEqual(email.subject, "Acme · New request #1 · Bug")
        self.assertIn(f"/backlog?item={item.id}", email.body)
        self.assertEqual(email.attachments, [])
        html = email.alternatives[0][0]
        self.assertIn(f"/backlog?item={item.id}", html)
        for detail in DETAILS:
            self.assertNotIn(detail, email.subject)
            self.assertNotIn(detail, email.body)
            self.assertNotIn(detail, html)

    def test_no_recipient_means_no_e_mail(self):
        from tripaulx.backlog.models import BacklogSettings

        BacklogSettings.load().notified_users.clear()
        self.assertEqual(self.send(self.reporter, screenshot=False).status_code, 201)
        self.assertEqual(mail.outbox, [])

    def test_inactive_user_is_not_notified(self):
        self.admin.is_active = False
        self.admin.save()
        self.send(self.reporter, screenshot=False)
        self.assertEqual(mail.outbox, [])


class ClosedItemNoticeTests(BacklogTestCase):
    def close(self, status: str, reply: str = "Fixed in today's release."):
        self.send(self.reporter, screenshot=False)
        self.item = BacklogItem.objects.get()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            return self.admin_api.patch(
                f"{ITEMS}{self.item.id}/",
                {"status": status, "reply": reply},
                format="json",
            )

    def test_done_notifies_the_sender_without_the_reply(self):
        response = self.close("done")
        self.assertEqual(response.status_code, 200)
        self.item.refresh_from_db()
        self.assertIsNotNone(self.item.closed_at)
        (email,) = mail.outbox
        self.assertEqual(email.to, ["reporter@example.com"])
        self.assertEqual(email.subject, "Acme · Your request #1 is done")
        self.assertIn(f"/backlog?item={self.item.id}", email.body)
        for detail in ("Fixed in today", *DETAILS):
            self.assertNotIn(detail, email.body)
            self.assertNotIn(detail, email.alternatives[0][0])

    def test_dismissed_has_its_own_subject(self):
        self.close("dismissed")
        self.assertEqual(mail.outbox[0].subject, "Acme · Your request #1 was dismissed")

    def test_intermediate_status_sends_nothing(self):
        self.close("in_progress")
        self.assertEqual(mail.outbox, [])

    def test_closing_twice_notifies_once_and_reopening_clears_the_date(self):
        self.close("done")
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.admin_api.patch(
                f"{ITEMS}{self.item.id}/", {"status": "dismissed"}, format="json"
            )
        self.assertEqual(mail.outbox, [])
        self.admin_api.patch(
            f"{ITEMS}{self.item.id}/", {"status": "in_review"}, format="json"
        )
        self.item.refresh_from_db()
        self.assertIsNone(self.item.closed_at)
