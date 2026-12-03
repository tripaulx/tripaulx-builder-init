"""A login opens a session; its tokens carry ``sid``, ``gen`` and ``schema``."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

from tests.pii_helpers import raw_value
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.tokens import access_for
from tripaulx.vault.pii.crypto import is_ciphertext

from .helpers import code_from_mail
from .session_helpers import SessionTestCase, access_claims, claims, session_of

AGENT = "Mozilla/5.0 (Test) Browser/1.0"


class SessionOpenTests(SessionTestCase):
    def _login(self):
        ticket = self.login(self.user).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail()}
        client = self.anon_api_client()
        return client.post(
            "/api/auth/login/verify/", body, format="json", HTTP_USER_AGENT=AGENT
        )

    def test_login_opens_a_web_session(self):
        resp = self._login()
        assert resp.status_code == 200
        session = session_of(resp.data["refresh"])
        assert session.user == self.user
        assert (session.client_kind, session.method) == ("web", "email")
        assert session.generation == 1 and session.revoked_at is None
        assert session.created_ip == "127.0.0.1" and session.user_agent == AGENT

    def test_device_facts_are_encrypted_at_rest(self):
        session = session_of(self._login().data["refresh"])
        for column in ("user_agent", "created_ip", "last_ip"):
            assert is_ciphertext(raw_value(AuthSession, session.pk, column))

    def test_tokens_carry_the_session_claims(self):
        refresh, access = (
            claims(self.pair["refresh"]),
            access_claims(self.pair["access"]),
        )
        assert refresh["sid"] == access["sid"]
        assert refresh["gen"] == 1
        assert refresh["schema"] == access["schema"] == connection.schema_name

    def test_refresh_expiry_is_the_session_idle_expiry(self):
        session = session_of(self.pair["refresh"])
        refresh = claims(self.pair["refresh"])
        assert refresh["exp"] == int(session.refresh_expires_at.timestamp())
        assert 12 * 3600 - 1 <= refresh["exp"] - refresh["iat"] <= 12 * 3600
        assert access_claims(self.pair["access"])["exp"] <= refresh["exp"]

    def test_web_sessions_have_an_absolute_maximum(self):
        session = session_of(self.pair["refresh"])
        thirty_days = timezone.now() + timedelta(days=30)
        assert abs((session.expires_at - thirty_days).total_seconds()) < 5

    def test_the_maximum_follows_the_setting(self):
        with self.settings(TRIPAULX={"SESSION_WEB_MAX_AGE": 3600}):
            session = sessions.open_session(self.user, None, "internal")
        assert session.refresh_expires_at == session.expires_at
        assert (session.expires_at - session.created_at) < timedelta(hours=1, seconds=5)

    def test_an_access_only_session_has_no_refresh(self):
        access = access_for(self.user)
        session = AuthSession.objects.get(pk=access["sid"])
        assert session.refresh_expires_at is None
        assert session.expires_at <= timezone.now() + timedelta(minutes=31)
        assert self.me(str(access)).status_code == 200
