"""Idle expiry, absolute maximum age and inactive users on refresh."""

from datetime import timedelta

from django.utils import timezone

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions

from .session_helpers import SessionTestCase, access_claims, claims, session_of


class LifetimeTests(SessionTestCase):
    def _session(self):
        return session_of(self.pair["refresh"])

    def test_a_refresh_never_outlives_the_maximum(self):
        soon = timezone.now() + timedelta(hours=1)
        AuthSession.objects.filter(pk=self._session().pk).update(expires_at=soon)
        resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 200
        assert claims(resp.data["refresh"])["exp"] == int(soon.timestamp())
        assert access_claims(resp.data["access"])["exp"] <= int(soon.timestamp())

    def test_past_the_maximum_the_session_expired(self):
        past = timezone.now() - timedelta(seconds=1)
        AuthSession.objects.filter(pk=self._session().pk).update(expires_at=past)
        resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 401
        assert resp.data["code"] == "session_expired"
        assert self.me(self.pair["access"]).data["code"] == "session_revoked"

    def test_an_expired_refresh_token_is_session_expired(self):
        session = self._session()
        session.refresh_expires_at = timezone.now() - timedelta(minutes=1)
        expired = sessions.pair(session)["refresh"]
        resp = self.refresh(expired)
        assert resp.status_code == 401
        assert resp.data["code"] == "session_expired"

    def test_an_inactive_user_ends_the_session(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 401
        assert resp.data["code"] == "session_revoked"
        assert self._session().revoked_reason == "inactive"

    def test_a_malformed_or_foreign_token_is_token_not_valid(self):
        resp = self.refresh("not-a-token")
        assert resp.status_code == 401
        assert resp.data["code"] == "token_not_valid"

    def test_an_empty_body_is_400(self):
        resp = self.anon_api_client().post(
            "/api/auth/token/refresh/", {}, format="json"
        )
        assert resp.status_code == 400 and resp.data["code"] == "invalid"

    def test_activity_is_recorded_on_refresh(self):
        before = self._session().last_seen_at
        self.anon_api_client().post(
            "/api/auth/token/refresh/",
            {"refresh": self.pair["refresh"]},
            format="json",
            HTTP_USER_AGENT="Agent/2",
        )
        session = self._session()
        assert session.last_seen_at > before and session.user_agent == "Agent/2"
