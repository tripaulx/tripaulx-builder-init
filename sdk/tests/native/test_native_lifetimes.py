"""Native lifetimes: 15 minutes, 30 days idle, 90 days at most."""

from datetime import timedelta

from django.utils import timezone

from tests.accounts.session_helpers import access_claims, claims, session_of
from tripaulx.accounts.models import AuthSession

from .helpers import COOKIES, REFRESH, NativeTestCase


class NativeLifetimeTests(NativeTestCase):
    def test_token_lifetimes(self):
        body = self.sign_in()
        access, refresh = access_claims(body["access"]), claims(body["refresh"])
        assert access["exp"] - access["iat"] == 15 * 60
        # The refresh ends when the session's idle window does, a few
        # milliseconds before the token is stamped: one second may be lost.
        assert 30 * 24 * 3600 - 1 <= refresh["exp"] - refresh["iat"] <= 30 * 24 * 3600

    def test_lifetimes_follow_the_settings(self):
        custom = {**COOKIES, "SESSION_NATIVE_ACCESS_SECONDS": 600}
        custom["SESSION_NATIVE_IDLE_SECONDS"] = 7 * 24 * 3600
        with self.settings(TRIPAULX=custom):
            body = self.sign_in()
        assert body["access_expires_in"] == 600
        assert 7 * 24 * 3600 - 1 <= body["refresh_expires_in"] <= 7 * 24 * 3600

    def test_refresh_never_passes_the_absolute_maximum(self):
        body = self.sign_in()
        session = session_of(body["refresh"])
        end = timezone.now() + timedelta(days=2)
        AuthSession.objects.filter(pk=session.pk).update(expires_at=end)
        resp = self.app().post(REFRESH, {"refresh": body["refresh"]}, format="json")
        assert resp.status_code == 200
        assert resp.data["refresh_expires_in"] <= 2 * 24 * 3600
        assert claims(resp.data["refresh"])["exp"] <= int(end.timestamp())

    def test_a_session_past_its_maximum_answers_session_expired(self):
        body = self.sign_in()
        past = timezone.now() - timedelta(seconds=1)
        AuthSession.objects.filter(pk=body["session"]["id"]).update(expires_at=past)
        resp = self.app().post(REFRESH, {"refresh": body["refresh"]}, format="json")
        assert resp.status_code == 401 and resp.data["code"] == "session_expired"
