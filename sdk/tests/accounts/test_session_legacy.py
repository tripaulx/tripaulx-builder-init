"""Tokens from before sessions: accepted, then adopted, never a mass logout."""

from django.db import connection
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import passwords
from tripaulx.accounts.services.tokens import CLAIM_SCHEMA

from .session_helpers import BASE, NO_GRACE, SessionTestCase, claims

LEGACY_OFF = {**BASE, "SESSION_LEGACY_TOKENS": False}


class LegacyTests(SessionTestCase):
    def setUp(self):
        super().setUp()
        # What the previous release issued: no sid, an OutstandingToken row.
        self.old = RefreshToken.for_user(self.user)
        self.old[CLAIM_SCHEMA] = connection.schema_name
        self.raw = str(self.old)

    def test_a_legacy_access_token_works_while_accepted(self):
        assert self.me(str(self.old.access_token)).status_code == 200
        with self.settings(TRIPAULX=LEGACY_OFF):
            resp = self.me(str(self.old.access_token))
        assert resp.status_code == 401 and resp.data["code"] == "session_revoked"

    def test_a_legacy_refresh_is_adopted_into_a_session(self):
        resp = self.refresh(self.raw)
        assert resp.status_code == 200
        session = AuthSession.objects.get(pk=claims(resp.data["refresh"])["sid"])
        assert session.method == "legacy" and session.legacy_jti == self.old["jti"]
        assert BlacklistedToken.objects.filter(token__jti=self.old["jti"]).exists()
        assert self.me(resp.data["access"]).status_code == 200

    def test_a_second_adoption_inside_the_window_converges(self):
        first = self.refresh(self.raw).data["refresh"]
        second = self.refresh(self.raw)
        assert second.status_code == 200
        assert claims(second.data["refresh"])["sid"] == claims(first)["sid"]
        assert AuthSession.objects.filter(legacy_jti=self.old["jti"]).count() == 1

    def test_after_the_window_the_legacy_token_is_refused(self):
        with self.settings(TRIPAULX=NO_GRACE):
            assert self.refresh(self.raw).status_code == 200
            resp = self.refresh(self.raw)
        assert resp.status_code == 401 and resp.data["code"] == "token_not_valid"

    def test_a_blacklisted_legacy_token_is_refused(self):
        self.old.blacklist()
        resp = self.refresh(self.raw)
        assert resp.status_code == 401 and resp.data["code"] == "token_not_valid"
        assert not AuthSession.objects.filter(legacy_jti=self.old["jti"]).exists()

    def test_no_adoption_once_legacy_tokens_are_off(self):
        with self.settings(TRIPAULX=LEGACY_OFF):
            resp = self.refresh(self.raw)
        assert resp.status_code == 401 and resp.data["code"] == "session_revoked"

    def test_ending_sessions_blacklists_legacy_refresh_tokens(self):
        passwords.end_sessions(self.user, "password_reset")
        assert BlacklistedToken.objects.filter(token__jti=self.old["jti"]).exists()
        assert self.refresh(self.raw).status_code == 401
