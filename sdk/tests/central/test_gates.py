"""Where each endpoint exists, the switch that turns it off, and the app code."""

from django.test import override_settings

from tests.accounts.helpers import LOGIN_VERIFY
from tripaulx.accounts.models import TotpDevice
from tripaulx.accounts.services import totp

from .helpers import (
    CODE,
    ENTER,
    FORGET,
    PASSWORD_URL,
    REDEEM,
    START,
    WORKSPACES,
    CentralTestCase,
)

OFF = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme", "CENTRAL_LOGIN_ENABLED": False}


class GateTests(CentralTestCase):
    def test_central_endpoints_do_not_exist_inside_a_workspace(self):
        client = self.anon_api_client()
        for path in (START, CODE, PASSWORD_URL, ENTER, FORGET):
            assert client.post(path, {}, format="json").status_code == 404
        assert client.get(WORKSPACES).status_code == 404

    def test_redeeming_does_not_exist_on_the_public_schema(self):
        raw = self.entry_pass(self.signed_in()).data["entry_pass"]
        resp = self.central("post", REDEEM, {"entry_pass": raw})
        assert resp.status_code == 404

    def test_switched_off(self):
        raw = self.entry_pass(self.signed_in()).data["entry_pass"]
        with override_settings(TRIPAULX=OFF):
            assert (
                self.central("post", START, {"email": "a@example.com"}).status_code
                == 404
            )
            assert self.redeem(raw).status_code == 404

    def test_account_with_an_app_is_still_asked_for_its_code(self):
        secret = totp.begin_setup(self.user).secret
        totp.confirm_setup(self.user, totp.code_at(secret))
        TotpDevice.objects.filter(user=self.user).update(last_step=0)
        resp = self.redeem(self.entry_pass(self.signed_in()).data["entry_pass"])
        assert resp.status_code == 200
        assert resp.data["mfa_required"] is True and resp.data["mfa_method"] == "totp"
        assert "access" not in resp.data
        body = {"ticket": resp.data["ticket"], "code": totp.code_at(secret)}
        done = self.anon_api_client().post(LOGIN_VERIFY, body, format="json")
        assert done.status_code == 200 and "access" in done.data
