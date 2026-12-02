"""The workspace passkey login, end to end, with only WebAuthn itself mocked.

The ticket, the stored challenge, the RP ID, the origins and the credential
lookup all run for real; py_webauthn's check is the only mock.
"""

from types import SimpleNamespace
from unittest import mock

from webauthn import base64url_to_bytes

from .helpers import AccountsTestCase, make_passkey

BEGIN = "/api/auth/passkey/login/begin/"
COMPLETE = "/api/auth/passkey/login/complete/"
WEBAUTHN = (
    "tripaulx.accounts.services.passkeys.assertions.verify_authentication_response"
)
CRED = "Y3JlZC1h"


class WorkspacePasskeyLoginTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.verified_user()
        self.key = make_passkey(self.user, CRED)
        self.domain = self.tenant.get_primary_domain().domain

    def _begin(self):
        resp = self.anon_api_client().post(BEGIN, {"email": self.user.email})
        assert resp.status_code == 200, resp.data
        return resp.data["ticket"], resp.data["options"]["challenge"]

    def _complete(self, ticket, ok=True):
        outcome = (
            {"return_value": SimpleNamespace(new_sign_count=7)}
            if ok
            else {"side_effect": ValueError("bad signature")}
        )
        body = {"ticket": ticket, "credential": {"id": CRED, "type": "public-key"}}
        with mock.patch(WEBAUTHN, **outcome) as checked:
            resp = self.anon_api_client().post(COMPLETE, body, format="json")
        return resp, checked

    def test_the_issued_challenge_host_and_key_are_checked(self):
        ticket, challenge = self._begin()
        resp, checked = self._complete(ticket)
        assert resp.status_code == 200, resp.data
        assert "access" in resp.data
        kwargs = checked.call_args.kwargs
        assert kwargs["expected_challenge"] == base64url_to_bytes(challenge)
        assert kwargs["expected_rp_id"] == self.domain
        assert kwargs["expected_origin"][0] == f"http://{self.domain}"
        assert kwargs["credential_public_key"] == base64url_to_bytes("pk")
        assert kwargs["credential_current_sign_count"] == 0

    def test_success_updates_the_counter_and_last_use(self):
        ticket, _challenge = self._begin()
        assert self._complete(ticket)[0].status_code == 200
        self.key.refresh_from_db()
        assert self.key.sign_count == 7
        assert self.key.last_used_at is not None

    def test_the_ticket_is_single_use(self):
        ticket, _challenge = self._begin()
        assert self._complete(ticket)[0].status_code == 200
        resp, checked = self._complete(ticket)
        assert resp.status_code == 400
        checked.assert_not_called()

    def test_a_failed_check_burns_the_ticket(self):
        ticket, _challenge = self._begin()
        assert self._complete(ticket, ok=False)[0].status_code == 400
        resp, checked = self._complete(ticket)
        assert resp.status_code == 400
        checked.assert_not_called()
        self.key.refresh_from_db()
        assert self.key.sign_count == 0
