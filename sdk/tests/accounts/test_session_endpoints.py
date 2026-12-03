"""``sessions/``: list, sign out one device, sign out the others."""

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.tokens import tokens_for

from .session_helpers import REVOKE_OTHERS, SESSIONS, SessionTestCase, session_of


class SessionEndpointTests(SessionTestCase):
    def setUp(self):
        super().setUp()
        self.other = tokens_for(self.user)
        self.client = self.bearer(self.pair["access"])
        self.mine = session_of(self.pair["refresh"])
        self.theirs = session_of(self.other["refresh"])

    def test_list_shows_the_live_sessions_and_marks_the_current(self):
        stranger = self.verified_user("other@example.com")
        tokens_for(stranger)
        ended = sessions.open_session(self.user, None, "internal")
        sessions.revoke(AuthSession.objects.filter(pk=ended.pk), "revoked")
        resp = self.client.get(SESSIONS)
        assert resp.status_code == 200
        found = {row["id"]: row for row in resp.data["results"]}
        assert set(found) == {str(self.mine.pk), str(self.theirs.pk)}
        assert found[str(self.mine.pk)]["current"] is True
        assert found[str(self.theirs.pk)]["current"] is False
        assert found[str(self.mine.pk)]["client_kind"] == "web"

    def test_the_address_is_masked(self):
        session = AuthSession.objects.get(pk=self.mine.pk)
        session.last_ip = "203.0.113.9"
        session.save(update_fields=["last_ip"])
        row = self.client.get(SESSIONS).data["results"]
        hints = {item["id"]: item["ip_hint"] for item in row}
        assert hints[str(self.mine.pk)] == "203.0.113.x"
        assert sessions.ip_hint("2001:db8:aa:bb::1") == "2001:db8:aa::/48"

    def test_sign_out_one_device(self):
        resp = self.client.delete(f"{SESSIONS}{self.theirs.pk}/")
        assert resp.status_code == 204
        assert session_of(self.other["refresh"]).revoked_reason == "revoked"
        assert self.me(self.other["access"]).status_code == 401
        assert self.me(self.pair["access"]).status_code == 200

    def test_someone_elses_session_is_404(self):
        stranger = tokens_for(self.verified_user("other@example.com"))
        sid = session_of(stranger["refresh"]).pk
        assert self.client.delete(f"{SESSIONS}{sid}/").data["code"] == "not_found"
        assert self.me(stranger["access"]).status_code == 200

    def test_ending_the_current_session_is_a_logout(self):
        assert self.client.delete(f"{SESSIONS}{self.mine.pk}/").status_code == 204
        assert self.me(self.pair["access"]).status_code == 401

    def test_revoke_others_keeps_the_current(self):
        resp = self.client.post(REVOKE_OTHERS, {}, format="json")
        assert resp.status_code == 200
        assert resp.data == {"revoked": 1, "legacy_remaining": False}
        assert self.me(self.other["access"]).status_code == 401
        assert self.me(self.pair["access"]).status_code == 200
        assert session_of(self.other["refresh"]).revoked_reason == "revoked_others"

    def test_the_endpoints_need_a_bearer(self):
        anon = self.anon_api_client()
        assert anon.get(SESSIONS).data["code"] == "not_authenticated"
        assert anon.post(REVOKE_OTHERS, {}, format="json").status_code == 401
