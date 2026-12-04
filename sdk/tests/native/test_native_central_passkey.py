"""Unlocking a workspace with a passkey from the app's central login."""

from types import SimpleNamespace
from unittest import mock

from django.test import override_settings

from tests.accounts.helpers import code_from_mail, make_passkey
from tests.central.helpers import APP
from tests.test_mobile_apps import ANDROID, HASH, TEAM_APP

from .central_helpers import NativeCentralTestCase
from .helpers import COOKIES

ASSERT = "tripaulx.accounts.services.passkeys.assertions.verify_authentication_response"
CRED = "Y3JlZC1h"
APPS = {"ios": [TEAM_APP], "android": [ANDROID]}
#: The app talks to the app host while the passkeys belong to the parent domain.
PINNED = {**COOKIES, "BASE_DOMAIN": APP, "WEBAUTHN_RP_ID": APP}


class NativeCentralPasskeyTests(NativeCentralTestCase):
    def setUp(self):
        super().setUp()
        override = override_settings(TRIPAULX={**PINNED, "MOBILE_APPS": APPS})
        override.enable()
        self.addCleanup(override.disable)
        make_passkey(self.user, CRED)

    def opened(self):
        email = {"email": self.user.email}
        started = self.app_central("post", "start/", email)
        body = {"ticket": started.data["ticket"], "code": code_from_mail()}
        return self.app_central("post", "code/", body).data["session"]

    def unlock(self, session):
        body = {"workspace": self.workspace_id}
        options = self.app_central("post", "passkey/options/", body, session)
        body["credential"] = {"id": CRED, "rawId": CRED, "type": "public-key"}
        found = {"return_value": SimpleNamespace(new_sign_count=1)}
        with mock.patch(ASSERT, **found) as checked:
            done = self.app_central("post", "passkey/verify/", body, session)
        return options, done, checked

    def test_the_app_unlocks_with_its_signed_origin(self):
        session = self.opened()
        listed = self.app_central("get", "workspaces/", session=session)
        assert listed.data["workspaces"][0]["passkey"] is True
        options, done, checked = self.unlock(session)
        assert options.status_code == 200 and options.data["options"]["rpId"] == APP
        assert done.status_code == 200, done.data
        assert done.data["workspaces"][0]["unlocked"] is True
        assert checked.call_args.kwargs["expected_origin"] == [f"https://{APP}", HASH]
        assert self.app_pass(session).status_code == 200

    def test_without_apps_passkeys_are_not_offered(self):
        with self.settings(TRIPAULX=PINNED):
            session = self.opened()
            listed = self.app_central("get", "workspaces/", session=session)
            options, _done, checked = self.unlock(session)
        assert listed.data["workspaces"][0]["passkey"] is False
        assert options.status_code == 400
        assert options.data["code"] == "passkey_unavailable"
        checked.assert_not_called()
