"""Native logout with an old refresh token: a reuse, never a mass sign-out."""

from tests.accounts.session_helpers import session_of
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services.tokens import tokens_for
from tripaulx.accounts.signals import refresh_reuse_detected
from tripaulx.tenants.models import WorkspaceEvent

from .helpers import COOKIES, LOGOUT, ME, REFRESH, NativeTestCase

NO_GRACE = {**COOKIES, "SESSION_REUSE_GRACE_SECONDS": {"web": 0, "native": 0}}


class NativeLogoutReuseTests(NativeTestCase):
    tripaulx = NO_GRACE

    def setUp(self):
        super().setUp()
        self.web = tokens_for(self.user)
        self.first = self.sign_in()
        body = {"refresh": self.first["refresh"]}
        self.newest = self.app().post(REFRESH, body, format="json").data
        self.seen: list[dict] = []
        refresh_reuse_detected.connect(self._receive)
        self.addCleanup(refresh_reuse_detected.disconnect, self._receive)

    def _receive(self, sender, **kwargs):
        self.seen.append(kwargs)

    def _web_alive(self) -> bool:
        browser = self.anon_api_client()
        browser.credentials(HTTP_AUTHORIZATION=f"Bearer {self.web['access']}")
        return browser.get(ME).status_code == 200

    def test_everywhere_with_an_old_generation_is_refused_as_a_reuse(self):
        data = {"refresh": self.first["refresh"], "everywhere": True}
        resp = self.app().post(LOGOUT, data, format="json")
        assert resp.status_code == 401 and resp.data["code"] == "not_authenticated"
        assert session_of(self.newest["refresh"]).revoked_reason == "reuse"
        assert self._web_alive()
        sid = self.first["session"]["id"]
        assert [item["session_id"] for item in self.seen] == [sid]
        assert WorkspaceEvent.objects.filter(action="auth.refresh_reuse").exists()

    def test_everywhere_with_the_current_generation_still_works(self):
        data = {"refresh": self.newest["refresh"], "everywhere": True}
        assert self.app().post(LOGOUT, data, format="json").status_code == 204
        assert not AuthSession.objects.filter(revoked_at__isnull=True).exists()
        assert not self.seen

    def test_a_plain_logout_with_an_old_generation_reports_the_reuse(self):
        data = {"refresh": self.first["refresh"]}
        assert self.app().post(LOGOUT, data, format="json").status_code == 204
        assert session_of(self.newest["refresh"]).revoked_reason == "reuse"
        assert len(self.seen) == 1 and self._web_alive()
