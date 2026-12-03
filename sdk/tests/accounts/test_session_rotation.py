"""Refresh families: rotation, the grace window and reuse detection."""

from tripaulx.accounts.services.sessions.issue import build_refresh
from tripaulx.accounts.services.tokens import tokens_for
from tripaulx.accounts.signals import refresh_reuse_detected
from tripaulx.tenants.models import WorkspaceEvent

from .session_helpers import BASE, NO_GRACE, SessionTestCase, claims, session_of


class RotationTests(SessionTestCase):
    def test_refresh_rotates_to_the_next_generation(self):
        resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 200
        first, second = claims(self.pair["refresh"]), claims(resp.data["refresh"])
        assert second["sid"] == first["sid"] and second["gen"] == 2
        assert session_of(resp.data["refresh"]).generation == 2
        assert self.me(resp.data["access"]).status_code == 200

    def test_previous_token_inside_the_grace_window_gets_the_current_one(self):
        rotated = self.refresh(self.pair["refresh"]).data["refresh"]
        again = self.refresh(self.pair["refresh"])
        assert again.status_code == 200
        assert claims(again.data["refresh"])["gen"] == 2
        session = session_of(rotated)
        assert session.generation == 2 and session.revoked_at is None
        assert self.refresh(rotated).status_code == 200

    def test_a_rotation_by_the_previous_release_keeps_the_generation(self):
        # SimpleJWT of the previous release copies the claims (same gen) into
        # a token with a new jti: it is the current generation here.
        copy = build_refresh(session_of(self.pair["refresh"]))
        assert claims(str(copy))["jti"] != claims(self.pair["refresh"])["jti"]
        assert self.refresh(str(copy)).status_code == 200


class ReuseTests(SessionTestCase):
    tripaulx = NO_GRACE

    def test_reuse_after_the_grace_window_revokes_the_family(self):
        newest = self.refresh(self.pair["refresh"]).data
        resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 401
        assert resp.data["code"] == "session_revoked"
        session = session_of(newest["refresh"])
        assert session.revoked_reason == "reuse"
        # The thief's copy and the legitimate newest tokens all stop at once.
        assert self.refresh(newest["refresh"]).status_code == 401
        assert self.me(newest["access"]).data["code"] == "session_revoked"

    def test_reuse_is_signalled_and_audited(self):
        seen = []

        def receiver(sender, **kwargs):
            seen.append(kwargs)

        refresh_reuse_detected.connect(receiver)
        self.addCleanup(refresh_reuse_detected.disconnect, receiver)
        self.refresh(self.pair["refresh"])
        self.refresh(self.pair["refresh"])
        sid = claims(self.pair["refresh"])["sid"]
        assert seen and seen[0]["session_id"] == sid
        assert seen[0]["user_id"] == self.user.pk
        events = WorkspaceEvent.objects.filter(action="auth.refresh_reuse")
        assert events.count() == 1 and events.get().detail["session"] == sid

    def test_an_older_generation_is_reuse_even_inside_the_window(self):
        with self.settings(TRIPAULX=BASE):  # the default 30 s window
            second = self.refresh(self.pair["refresh"]).data["refresh"]
            self.refresh(second)
            resp = self.refresh(self.pair["refresh"])
        assert resp.status_code == 401
        assert session_of(second).revoked_reason == "reuse"

    def test_other_sessions_of_the_user_survive_a_reuse(self):
        other = self.refresh(tokens_for(self.user)["refresh"])
        self.refresh(self.pair["refresh"])
        self.refresh(self.pair["refresh"])
        assert other.status_code == 200
        assert self.me(other.data["access"]).status_code == 200
