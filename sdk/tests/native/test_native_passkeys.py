"""Passkeys in the apps: their signed origins, never the request's own."""

from types import SimpleNamespace
from unittest import mock

from tests.accounts.helpers import make_passkey
from tests.test_mobile_apps import ANDROID, HASH, TEAM_APP
from tripaulx.accounts.models import AuthSession

from .helpers import COOKIES, N, NativeTestCase

BEGIN = f"{N}passkey/login/begin/"
COMPLETE = f"{N}passkey/login/complete/"
REGISTER_BEGIN = f"{N}passkey/register/begin/"
REGISTER_COMPLETE = f"{N}passkey/register/complete/"
ASSERT = "tripaulx.accounts.services.passkeys.assertions.verify_authentication_response"
REGISTER = "tripaulx.accounts.services.passkeys.ceremonies.verify_registration_response"
CRED = "Y3JlZC1h"
APPS = {**COOKIES, "MOBILE_APPS": {"ios": [TEAM_APP], "android": [ANDROID]}}


class NativePasskeyLoginTests(NativeTestCase):
    tripaulx = APPS

    def setUp(self):
        super().setUp()
        make_passkey(self.user, CRED)
        self.domain = self.tenant.get_primary_domain().domain

    def login(self, client=None):
        client = client or self.app()
        begun = client.post(BEGIN, {"email": self.user.email}, format="json")
        assert begun.status_code == 200, begun.data
        body = {"ticket": begun.data["ticket"], "credential": {"id": CRED}}
        found = {"return_value": SimpleNamespace(new_sign_count=1)}
        with mock.patch(ASSERT, **found) as checked:
            done = client.post(COMPLETE, body, format="json")
        return done, checked

    def test_the_apps_origins_are_checked_and_a_native_session_opens(self):
        done, checked = self.login()
        assert done.status_code == 200, done.data
        origins = checked.call_args.kwargs["expected_origin"]
        assert origins == [f"https://{self.domain}", HASH]
        assert checked.call_args.kwargs["expected_rp_id"] == self.domain
        assert "refresh" in done.data and not done.cookies
        session = AuthSession.objects.get(pk=done.data["session"]["id"])
        assert session.client_kind == "ios" and session.method == "passkey"

    def test_without_apps_no_passkey_is_accepted(self):
        with self.settings(TRIPAULX=COOKIES):
            done, checked = self.login()
        assert done.status_code == 400
        checked.assert_not_called()

    def test_user_verification_can_be_required(self):
        with self.settings(TRIPAULX={**APPS, "WEBAUTHN_REQUIRE_UV": True}):
            begun = self.app().post(BEGIN, {"email": self.user.email}, format="json")
            done, checked = self.login()
        assert begun.data["options"]["userVerification"] == "required"
        assert checked.call_args.kwargs["require_user_verification"] is True


class NativePasskeyRegisterTests(NativeTestCase):
    tripaulx = APPS

    def test_an_app_registers_a_passkey_for_its_origins(self):
        client = self.app(access=self.sign_in()["access"])
        begun = client.post(REGISTER_BEGIN, {}, format="json")
        assert begun.status_code == 200, begun.data
        verified = SimpleNamespace(
            credential_id=b"new", credential_public_key=b"pk", sign_count=0, aaguid=""
        )
        body = {"credential": {"id": "bmV3"}, "name": "iPhone"}
        with mock.patch(REGISTER, return_value=verified) as checked:
            done = client.post(REGISTER_COMPLETE, body, format="json")
        assert done.status_code == 201, done.data
        domain = self.tenant.get_primary_domain().domain
        assert checked.call_args.kwargs["expected_origin"] == [
            f"https://{domain}",
            HASH,
        ]
