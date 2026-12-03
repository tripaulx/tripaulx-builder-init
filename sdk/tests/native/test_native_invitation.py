"""Informative invitation accepted from the app: no cookies, browsers refused."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient

from tests.accounts.helpers import code_from_mail
from tests.central.helpers import APP
from tripaulx.accounts.services import invitations

from .central_helpers import C, NativeCentralTestCase
from .helpers import COOKIES, ENTER, OTHER_INSTALL, app_headers

GUEST = "guest@example.com"
PASSWORD = "a-brand-new-password-77"
INFORMATIVE = {**COOKIES, "INVITATION_MODE": "informative"}


class NativeInvitationTests(NativeCentralTestCase):
    def setUp(self) -> None:
        """Informative invitations on top of the native settings."""
        super().setUp()
        override = override_settings(TRIPAULX=INFORMATIVE)
        override.enable()
        self.addCleanup(override.disable)
        invitations.create(
            self.user,
            GUEST,
            "member",
            origin=f"http://{self.tenant.get_primary_domain().domain}",
            workspace=self.tenant.name,
        )

    def _session(self, installation: str | None = None) -> str:
        extra = {"installation": installation} if installation else {}
        started = self.app_central("post", "start/", {"email": GUEST}, **extra)
        body = {"ticket": started.data["ticket"], "code": code_from_mail()}
        opened = self.app_central("post", "code/", body, **extra)
        assert opened.status_code == 200, opened.data
        assert "invitation" in opened.data["workspaces"][0]
        return str(opened.data["session"])

    def _body(self) -> dict:
        return {
            "workspace": self.workspace_id,
            "full_name": "Bia Souza",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
        }

    def test_accept_enter_and_redeem_from_the_app(self):
        session = self._session()
        resp = self.app_central("post", "invitations/accept/", self._body(), session)
        assert resp.status_code == 200, resp.data
        assert resp.data["workspaces"][0]["unlocked"] is True
        issued = self.app_pass(session)
        assert issued.data["enter_url"].endswith("/api/native/v1/auth/enter/")
        client = self.anon_api_client()
        redeemed = client.post(
            ENTER,
            {"entry_pass": issued.data["entry_pass"]},
            format="json",
            **app_headers(),
        )
        assert redeemed.status_code == 200, redeemed.data
        assert not redeemed.cookies

    def test_another_installation_cannot_use_the_session(self):
        session = self._session()
        resp = self.app_central(
            "post", "invitations/accept/", self._body(), session, OTHER_INSTALL
        )
        assert resp.status_code == 401 and resp.data["code"] == "session_expired"
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_a_browser_is_refused(self):
        session = self._session()
        client = APIClient(HTTP_HOST=APP)
        headers = app_headers(HTTP_ORIGIN="http://sdk.test")
        client.credentials(HTTP_X_CENTRAL_SESSION=session, **headers)
        resp = client.post(f"{C}invitations/accept/", self._body(), format="json")
        connection.set_tenant(self.tenant)
        assert resp.status_code == 403 and resp.data["code"] == "browser_not_allowed"
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_a_trusted_device_session_must_type_a_code(self):
        started = self.app_central("post", "start/", {"email": GUEST})
        body = {
            "ticket": started.data["ticket"],
            "code": code_from_mail(),
            "trust_device": True,
        }
        token = self.app_central("post", "code/", body).data["device_token"]
        start = {"email": GUEST, "device_token": token}
        session = self.app_central("post", "start/", start).data["session"]
        resp = self.app_central("post", "invitations/accept/", self._body(), session)
        assert resp.status_code == 403 and resp.data["code"] == "code_required"
        again = self.app_central("post", "start/", {**start, "require_code": True})
        assert "ticket" in again.data
        assert not get_user_model().objects.filter(email=GUEST).exists()
