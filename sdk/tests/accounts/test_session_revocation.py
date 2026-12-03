"""Revocation: logout, everywhere, password change and reset, deactivation."""

from tripaulx.accounts.services import passwords
from tripaulx.accounts.services.tokens import tokens_for

from .helpers import PASSWORD, code_from_mail
from .session_helpers import LOGOUT, SessionTestCase, claims, session_of

NEW = "another-strong-password-77"


class LogoutTests(SessionTestCase):
    def test_logout_ends_the_bearer_session_and_its_access_at_once(self):
        client = self.bearer(self.pair["access"])
        assert client.post(LOGOUT, {}, format="json").status_code == 204
        assert session_of(self.pair["refresh"]).revoked_reason == "logout"
        assert self.me(self.pair["access"]).status_code == 401
        assert self.refresh(self.pair["refresh"]).status_code == 401

    def test_logout_also_ends_the_family_of_the_given_refresh(self):
        other = tokens_for(self.user)
        body = {"refresh": other["refresh"]}
        self.bearer(self.pair["access"]).post(LOGOUT, body, format="json")
        assert self.me(other["access"]).status_code == 401

    def test_a_refresh_of_someone_else_is_ignored(self):
        stranger = tokens_for(self.verified_user("other@example.com"))
        body = {"refresh": stranger["refresh"]}
        self.bearer(self.pair["access"]).post(LOGOUT, body, format="json")
        assert self.me(stranger["access"]).status_code == 200

    def test_everywhere_ends_every_session(self):
        other = tokens_for(self.user)
        body = {"everywhere": True}
        resp = self.bearer(self.pair["access"]).post(LOGOUT, body, format="json")
        assert resp.status_code == 204
        for pair in (self.pair, other):
            assert self.me(pair["access"]).status_code == 401
            assert session_of(pair["refresh"]).revoked_reason == "logout_everywhere"


class PasswordTests(SessionTestCase):
    def test_change_keeps_and_rotates_the_current_session(self):
        other = tokens_for(self.user)
        body = {
            "current_password": PASSWORD,
            "new_password": NEW,
            "new_password_confirm": NEW,
        }
        client = self.bearer(self.pair["access"])
        resp = client.post("/api/auth/password/change/", body, format="json")
        assert resp.status_code == 200
        fresh = claims(resp.data["refresh"])
        assert fresh["sid"] == claims(self.pair["refresh"])["sid"]
        assert fresh["gen"] == 2
        assert self.me(resp.data["access"]).status_code == 200
        assert self.me(other["access"]).status_code == 401
        assert session_of(other["refresh"]).revoked_reason == "password_changed"

    def test_reset_ends_every_session(self):
        self.anon_api_client().post("/api/auth/password/reset/", {"email": self.email})
        passwords.confirm_reset(self.email, code_from_mail(), NEW)
        assert self.me(self.pair["access"]).status_code == 401
        assert session_of(self.pair["refresh"]).revoked_reason == "password_reset"

    def test_deactivation_ends_every_session(self):
        passwords.end_sessions(self.user)
        assert session_of(self.pair["refresh"]).revoked_reason == "deactivated"
        assert self.me(self.pair["access"]).status_code == 401
