"""A trusted browser skips the e-mail code, and only the code."""

from datetime import timedelta

from django.contrib import admin
from django.core import mail
from django.db import connection
from django.test import RequestFactory, override_settings
from django.utils import timezone

from tests.accounts.helpers import code_from_mail
from tripaulx.central.models import CentralDevice, EmailProof, hash_token

from .helpers import CODE, EMAIL, START, CentralTestCase

FORGET_DEVICE = "/api/central/devices/forget/"
OFF = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme", "CENTRAL_TRUSTED_DEVICES": False}


class TrustedBrowserTests(CentralTestCase):
    def _trusted(self) -> str:
        ticket = self.central("post", START, {"email": EMAIL}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail(), "trust_device": True}
        data = self.central("post", CODE, body).data
        assert data["device_token_max_age"] == 30 * 24 * 3600
        mail.outbox = []
        return str(data["device_token"])

    def _start(self, token: str, email: str = EMAIL):
        return self.central("post", START, {"email": email, "device_token": token})

    def test_no_token_unless_asked(self):
        assert "device_token" not in self.prove()

    def test_trusted_browser_skips_the_code(self):
        resp = self._start(self._trusted())
        assert resp.status_code == 200
        assert resp.data["trusted_device"] is True and resp.data["session"]
        assert "ticket" not in resp.data
        assert mail.outbox == []

    def test_the_password_is_still_asked(self):
        data = self._start(self._trusted()).data
        assert data["workspaces"][0]["unlocked"] is False
        assert self.entry_pass(data["session"]).status_code == 403

    def test_token_of_one_address_does_not_work_for_another(self):
        resp = self._start(self._trusted(), email="other@example.com")
        assert "ticket" in resp.data and "session" not in resp.data

    def test_unknown_token_falls_back_to_the_code(self):
        resp = self._start("not-a-token")
        assert "ticket" in resp.data
        assert len(mail.outbox) == 1

    def test_expired_browser_is_asked_for_the_code(self):
        token = self._trusted()
        CentralDevice.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert "ticket" in self._start(token).data

    def test_only_the_hash_is_stored(self):
        token = self._trusted()
        assert CentralDevice.objects.get().token_hash == hash_token(token)

    def test_forgetting_the_browser(self):
        token = self._trusted()
        resp = self.central("post", FORGET_DEVICE, {"device_token": token})
        assert resp.status_code == 204
        assert "ticket" in self._start(token).data
        again = self.central("post", FORGET_DEVICE, {"device_token": token})
        assert again.status_code == 204

    def test_switched_off(self):
        token = self._trusted()
        with override_settings(TRIPAULX=OFF):
            assert "ticket" in self._start(token).data
            ticket = self.central("post", START, {"email": "b@example.com"}).data
            assert "ticket" in ticket


class CentralAdminTests(CentralTestCase):
    """The tables hold every workspace's rows: public admin only, read-only."""

    def test_hidden_in_a_workspace_and_read_only_on_public(self):
        model_admin = admin.site._registry[EmailProof]
        request = RequestFactory().get("/")
        request.user = type(self.user)(is_superuser=True, is_staff=True, is_active=True)
        assert not model_admin.has_module_permission(request)
        assert not model_admin.has_view_permission(request)
        connection.set_schema_to_public()
        try:
            assert model_admin.has_view_permission(request)
            assert model_admin.has_delete_permission(request)
            assert not model_admin.has_add_permission(request)
            assert not model_admin.has_change_permission(request)
        finally:
            connection.set_tenant(self.tenant)
