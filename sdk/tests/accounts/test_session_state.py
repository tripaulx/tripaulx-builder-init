"""The per-request session check: cache first, database when it misses or fails."""

from unittest import mock

from django.core.cache import cache

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.sessions import state

from .session_helpers import SessionTestCase, claims


class StateTests(SessionTestCase):
    def setUp(self):
        super().setUp()
        self.sid = claims(self.pair["refresh"])["sid"]

    def test_the_state_is_cached_after_the_first_request(self):
        assert self.me(self.pair["access"]).status_code == 200
        assert cache.get(state.key(self.sid)) == state.ACTIVE

    def test_a_revocation_beats_a_cached_active_state(self):
        assert self.me(self.pair["access"]).status_code == 200
        sessions.revoke(AuthSession.objects.filter(pk=self.sid), "revoked")
        assert self.me(self.pair["access"]).data["code"] == "session_revoked"

    def test_a_cache_miss_asks_the_database(self):
        AuthSession.objects.filter(pk=self.sid).update(revoked_at="2026-01-01T00:00Z")
        cache.clear()
        assert self.me(self.pair["access"]).status_code == 401

    def test_a_failing_cache_falls_back_to_the_database(self):
        down = mock.Mock(side_effect=OSError("cache down"))
        broken = mock.Mock(get=down, set_many=down, delete_many=down)
        with mock.patch.object(state, "cache", broken):
            assert self.me(self.pair["access"]).status_code == 200
            sessions.revoke(AuthSession.objects.filter(pk=self.sid), "revoked")
            assert self.me(self.pair["access"]).status_code == 401

    def test_a_token_with_a_garbage_sid_is_refused(self):
        assert state.is_active("not-a-uuid") is False
