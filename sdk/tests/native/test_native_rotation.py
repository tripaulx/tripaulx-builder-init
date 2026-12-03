"""Refresh over the native routes: rotation, reuse, other installs, channels."""

from tests.accounts.session_helpers import claims, session_of
from tripaulx.accounts.services.tokens import tokens_for

from .helpers import (
    COOKIES,
    ME,
    OTHER_INSTALL,
    REFRESH,
    WEB_REFRESH,
    NativeTestCase,
)

NO_GRACE = {**COOKIES, "SESSION_REUSE_GRACE_SECONDS": {"web": 0, "native": 0}}


class NativeRotationTests(NativeTestCase):
    def _refresh(self, raw: str, installation: str | None = None):
        client = self.app(installation) if installation else self.app()
        return client.post(REFRESH, {"refresh": raw}, format="json")

    def test_rotation_bumps_the_generation(self):
        first = self.sign_in()
        resp = self._refresh(first["refresh"])
        assert claims(resp.data["refresh"])["gen"] == 2
        assert session_of(resp.data["refresh"]).generation == 2

    def test_a_retry_inside_the_grace_window_gets_the_current_pair(self):
        first = self.sign_in()
        self._refresh(first["refresh"])
        again = self._refresh(first["refresh"])
        assert again.status_code == 200
        assert claims(again.data["refresh"])["gen"] == 2
        assert session_of(again.data["refresh"]).revoked_at is None

    def test_reuse_after_the_window_revokes_the_whole_session(self):
        first = self.sign_in()
        with self.settings(TRIPAULX=NO_GRACE):
            newest = self._refresh(first["refresh"]).data
            reused = self._refresh(first["refresh"])
        assert reused.status_code == 401
        assert reused.data["code"] == "session_revoked"
        assert session_of(newest["refresh"]).revoked_reason == "reuse"
        assert self._refresh(newest["refresh"]).status_code == 401
        me = self.app(access=newest["access"]).get(ME)
        assert me.status_code == 401 and me.data["code"] == "session_revoked"

    def test_a_token_copied_to_another_installation_ends_the_session(self):
        first = self.sign_in()
        resp = self._refresh(first["refresh"], OTHER_INSTALL)
        assert resp.status_code == 401 and resp.data["code"] == "session_revoked"
        assert session_of(first["refresh"]).revoked_reason == "installation_mismatch"
        assert self._refresh(first["refresh"]).status_code == 401

    def test_a_web_token_on_the_native_route_ends_its_session(self):
        web = tokens_for(self.user)
        resp = self._refresh(web["refresh"])
        assert resp.status_code == 401
        assert session_of(web["refresh"]).revoked_reason == "cross_channel"

    def test_a_native_token_on_the_web_route_ends_its_session(self):
        first = self.sign_in()
        body = {"refresh": first["refresh"]}
        resp = self.anon_api_client().post(WEB_REFRESH, body, format="json")
        assert resp.status_code == 401
        assert session_of(first["refresh"]).revoked_reason == "cross_channel"

    def test_the_refresh_cookie_alone_is_ignored(self):
        first = self.sign_in()
        client = self.app()
        client.cookies["tpsdk_refresh"] = first["refresh"]
        resp = client.post(REFRESH, {}, format="json")
        assert resp.status_code == 400 and resp.data["code"] == "invalid"
