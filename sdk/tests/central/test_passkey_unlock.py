"""The passkey ceremony of the central login, in subdomain and path mode."""

from django.contrib.auth import get_user_model
from webauthn import base64url_to_bytes

from tests.accounts.helpers import make_passkey
from tripaulx.accounts.models import WebAuthnCredential

from .helpers import APP, WORKSPACES
from .passkey_helpers import (
    CRED,
    OPTIONS,
    OTHER_CRED,
    PATH,
    SUBDOMAIN,
    VERIFY,
    PasskeyTestCase,
)

UNKNOWN = "0d3f6c1e-3a54-4d0c-9a0e-5a4a1c2b3d4e"


class CeremonyRules:
    """Every rule of the ceremony; the subclasses pick the routing mode."""

    def setUp(self):
        super().setUp()
        self.session = self.prove()["session"]

    def test_the_list_says_a_passkey_can_unlock(self):
        data = self.central("get", WORKSPACES, session=self.session).data
        assert data["workspaces"][0]["passkey"] is True
        assert data["workspaces"][0]["unlocked"] is False

    def test_options_name_the_accounts_passkey_and_the_rp_id(self):
        resp = self.options(self.session)
        assert resp.status_code == 200, resp.data
        assert resp.data["options"]["rpId"] == APP
        assert [c["id"] for c in resp.data["options"]["allowCredentials"]] == [CRED]
        assert resp.data["expires_in"] == 300

    def test_a_valid_assertion_unlocks_the_workspace(self):
        issued = self.options(self.session).data["options"]["challenge"]
        resp, checked = self.verify(self.session)
        assert resp.status_code == 200, resp.data
        assert resp.data["workspaces"][0]["unlocked"] is True
        kwargs = checked.call_args.kwargs
        assert kwargs["expected_challenge"] == base64url_to_bytes(issued)
        assert kwargs["expected_rp_id"] == APP
        assert kwargs["expected_origin"] == [f"http://{APP}"]
        stored_key = base64url_to_bytes(self.key.public_key)
        assert kwargs["credential_public_key"] == stored_key
        assert kwargs["credential_current_sign_count"] == 0
        self.key.refresh_from_db()
        assert self.key.sign_count == 1 and self.key.last_used_at is not None

    def test_no_workspace_token_comes_from_the_central_side(self):
        bodies = [self.options(self.session).data, self.verify(self.session)[0].data]
        for body in bodies:
            assert "access" not in body and "refresh" not in body

    def test_a_failed_assertion_is_refused(self):
        self.options(self.session)
        resp, _checked = self.verify(self.session, ok=False)
        assert resp.status_code == 401
        assert not self.unlocked(self.session)

    def test_the_challenge_is_single_use(self):
        self.options(self.session)
        assert self.verify(self.session)[0].status_code == 200
        assert self.verify(self.session)[0].status_code == 401

    def test_a_failure_burns_the_challenge(self):
        self.options(self.session)
        assert self.verify(self.session, ok=False)[0].status_code == 401
        resp, checked = self.verify(self.session)
        assert resp.status_code == 401
        checked.assert_not_called()

    def test_without_options_nothing_is_checked(self):
        resp, checked = self.verify(self.session)
        assert resp.status_code == 401
        checked.assert_not_called()

    def test_the_challenge_belongs_to_the_session(self):
        self.options(self.session)
        other = self.prove()["session"]
        assert self.verify(other)[0].status_code == 401
        assert not self.unlocked(other)

    def test_both_steps_need_a_central_session(self):
        assert self.options("").status_code == 401
        assert self.verify("")[0].status_code == 401

    def test_unknown_workspace_answers_like_one_without_passkeys(self):
        unknown = self.options(self.session, UNKNOWN)
        WebAuthnCredential.objects.all().delete()
        without = self.options(self.session)
        assert unknown.status_code == without.status_code == 400
        assert unknown.data == without.data
        assert unknown.data["passkey_unavailable"] is True

    def test_unknown_workspace_fails_like_a_bad_assertion(self):
        unknown = self.verify(self.session, workspace=UNKNOWN)[0]
        self.options(self.session)
        bad = self.verify(self.session, ok=False)[0]
        assert (unknown.status_code, unknown.data) == (bad.status_code, bad.data)

    def test_a_passkey_of_another_account_is_refused(self):
        other = get_user_model().objects.create_user(
            email="other@example.com", password="x-strong-password-91"
        )
        make_passkey(other, OTHER_CRED)
        self.options(self.session)
        resp, checked = self.verify(self.session, cred=OTHER_CRED)
        assert resp.status_code == 401
        checked.assert_not_called()

    def test_options_never_leak_without_a_proven_email(self):
        for path in (OPTIONS, VERIFY):
            body = {"workspace": self.workspace_id, "credential": {"id": CRED}}
            resp = self.central("post", path, body)
            assert resp.status_code == 401
            assert "options" not in resp.data and "passkey" not in resp.data


class SubdomainCeremonyTests(CeremonyRules, PasskeyTestCase):
    tripaulx = SUBDOMAIN


class PathCeremonyTests(CeremonyRules, PasskeyTestCase):
    tripaulx = PATH
