"""Trusted domains: adding one needs the password or an own passkey."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from tests.storage.helpers import override_tripaulx
from tripaulx.backlog.models import BacklogSettings, NoticeEmail
from tripaulx.backlog.services.recipients import normalize_domain

from .helpers import PASSWORD, SETTINGS, BacklogTestCase

REAUTH = "tripaulx.backlog.services.reauth.passkeys"


class DomainTests(BacklogTestCase):
    def add(self, domain: str = "partner.example.com", **proof: Any) -> Any:
        proof = proof or {"password": PASSWORD}
        return self.admin_api.post(
            f"{SETTINGS}domains/", {"domain": domain, **proof}, format="json"
        )

    def domains(self) -> list[str]:
        return BacklogSettings.load().trusted_domains

    def test_adding_needs_a_proof(self):
        response = self.admin_api.post(
            f"{SETTINGS}domains/", {"domain": "partner.example.com"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.domains(), [])

    def test_wrong_password_is_refused(self):
        response = self.add(password="wrong")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Wrong password.")
        self.assertEqual(self.domains(), [])

    def test_right_password_adds_the_normalized_domain_once(self):
        response = self.add(" @Partner.Example.COM ")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["trusted_domains"], ["partner.example.com"])
        self.add("partner.example.com")
        self.assertEqual(self.domains(), ["partner.example.com"])

    def test_invalid_domain_is_400(self):
        self.assertEqual(self.add("not a domain").status_code, 400)
        self.assertIsNone(normalize_domain("example"))
        self.assertIsNone(normalize_domain("-bad.example.com"))

    def test_passkey_only_account_cannot_use_the_password(self):
        with patch(f"{REAUTH}.password_login_blocked", return_value=True):
            response = self.add()
        self.assertEqual(response.status_code, 400)
        self.assertIn("passkey", response.data["detail"])
        self.assertEqual(self.domains(), [])

    def test_own_passkey_adds(self):
        stored = SimpleNamespace(user_id=self.admin.pk)
        with patch(f"{REAUTH}.verify_authentication", return_value=stored):
            response = self.add(ticket="t", credential={"id": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.domains(), ["partner.example.com"])

    def test_passkey_of_another_account_is_refused(self):
        stored = SimpleNamespace(user_id=self.reporter.pk)
        with patch(f"{REAUTH}.verify_authentication", return_value=stored):
            response = self.add(ticket="t", credential={"id": "x"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.domains(), [])

    def test_passkey_challenge_needs_a_passkey(self):
        response = self.admin_api.post(f"{SETTINGS}reauth/passkey/")
        self.assertEqual(response.status_code, 400)

    def test_only_admins(self):
        response = self.reporter_api.post(
            f"{SETTINGS}domains/",
            {"domain": "example.org", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_limit_of_domains(self):
        with override_tripaulx(BACKLOG_MAX_TRUSTED_DOMAINS=1):
            self.assertEqual(self.add().status_code, 200)
            response = self.add("other.example.com")
        self.assertEqual(response.status_code, 400)
        self.assertIn("limit", response.data["detail"])

    def test_removing_a_domain_takes_its_e_mails(self):
        self.add()
        self.admin_api.post(
            f"{SETTINGS}emails/", {"email": "lia@partner.example.com"}, format="json"
        )
        self.assertTrue(NoticeEmail.objects.exists())
        response = self.admin_api.delete(f"{SETTINGS}domains/partner.example.com/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["trusted_domains"], [])
        self.assertFalse(NoticeEmail.objects.exists())
