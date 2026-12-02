"""Redeeming a pass: every rule of ``central.services.passes``."""

from datetime import timedelta

from django.utils import timezone

from tests.accounts.helpers import make_passkey
from tripaulx.central.models import EmailProof, EntryPass

from .helpers import CentralTestCase


class PassRuleTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        self.raw = self.entry_pass(self.signed_in()).data["entry_pass"]

    def _refused(self, **headers) -> bool:
        return self.redeem(self.raw, **headers).status_code == 401

    def test_single_use(self):
        assert self.redeem(self.raw).status_code == 200
        assert self._refused()

    def test_unknown_pass(self):
        assert self.redeem("not-a-pass").status_code == 401

    def test_expired_pass(self):
        EntryPass.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert self._refused()

    def test_pass_of_another_workspace(self):
        EntryPass.objects.update(target_schema="other_workspace")
        assert self._refused()

    def test_a_refused_pass_is_burned_anyway(self):
        EntryPass.objects.update(target_schema="other_workspace")
        assert self._refused()
        EntryPass.objects.update(target_schema=self.tenant.schema_name)
        assert self._refused()
        assert EntryPass.objects.get().consumed_at is not None

    def test_user_id_must_be_the_one_of_the_pass_e_mail(self):
        other = self.make_user(email="other@example.com")
        EntryPass.objects.update(user_id=str(other.pk))
        assert self._refused()

    def test_inactive_account(self):
        type(self.user).objects.filter(pk=self.user.pk).update(is_active=False)
        assert self._refused()

    def test_changed_e_mail_is_no_longer_proven(self):
        type(self.user).objects.filter(pk=self.user.pk).update(email="new@example.com")
        EntryPass.objects.update(email="new@example.com")
        assert self._refused()

    def test_account_without_a_proof(self):
        EmailProof.objects.all().delete()
        assert self._refused()

    def test_passkey_only_account(self):
        make_passkey(self.user)
        type(self.user).objects.filter(pk=self.user.pk).update(
            password_login_disabled=True
        )
        assert self._refused()

    def test_origin_of_another_site_is_refused_and_burns_nothing(self):
        assert self._refused(HTTP_ORIGIN="https://evil.example")
        assert EntryPass.objects.get().consumed_at is None

    def test_origin_of_the_central_login_is_accepted(self):
        resp = self.redeem(self.raw, HTTP_ORIGIN="http://sdk.test")
        assert resp.status_code == 200

    def test_refusal_does_not_say_why(self):
        EntryPass.objects.update(target_schema="other_workspace")
        body = self.redeem(self.raw).data
        # The code is the same for every reason: it never says why either.
        assert set(body) == {"detail", "code"}
        assert body["code"] == "pass_refused"
        assert "workspace" not in body["detail"].lower()
