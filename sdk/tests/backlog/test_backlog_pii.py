"""Requests and outside addresses keep their personal data encrypted."""

from __future__ import annotations

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.backlog.models import BacklogItem, BacklogSettings, NoticeEmail
from tripaulx.backlog.services import trusted_domains
from tripaulx.vault.pii import index

from .helpers import ITEMS, BacklogTestCase


class BacklogPersonalDataTests(BacklogTestCase):
    def test_request_text_page_context_and_sender_are_ciphertexts(self):
        response = self.send(self.reporter, screenshot=False)
        assert response.status_code == 201, response.data
        item = BacklogItem.objects.get()
        assert_encrypted(
            BacklogItem,
            item.pk,
            "description",
            "page_url",
            "page_title",
            "context",
            "created_by_label",
        )
        assert_absent(BacklogItem, "save button", "orders", "souza", "1440")
        body = self.reporter_api.get(f"{ITEMS}{item.pk}/").data
        assert body["context"] == {"viewport": [1440, 900], "dpr": 2}
        assert (body["page_url"], body["created_by_label"]) == (
            "/orders?page=2",
            "Ana Souza",
        )

    def _outside(self, email: str) -> NoticeEmail:
        return NoticeEmail.objects.create(email=email, added_by=self.admin)

    def test_outside_address_is_encrypted_unique_and_indexed_by_domain(self):
        item = self._outside("Carl@Partner.example.com")
        assert_encrypted(NoticeEmail, item.pk, "email")
        assert_absent(NoticeEmail, "carl", "partner.example")
        assert item.email_index == index.index("carl@partner.example.com", "email")
        assert NoticeEmail.objects.filter(email="carl@partner.example.com").exists()
        assert item.email_domain_index == index.index(
            "partner.example.com", "email_domain"
        )

    def test_removing_a_domain_removes_its_addresses(self):
        settings = BacklogSettings.load()
        settings.trusted_domains = ["partner.example.com", "other.example.com"]
        settings.save()
        self._outside("carl@partner.example.com")
        kept = self._outside("dana@other.example.com")
        trusted_domains.remove("PARTNER.example.com")
        assert list(NoticeEmail.objects.all()) == [kept]
