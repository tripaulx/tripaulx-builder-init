"""The password step: unlocking, locking again and the lockout."""

from tests.accounts.helpers import PASSWORD, make_passkey

from .helpers import WORKSPACES, CentralTestCase


class UnlockTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        self.session = self.prove()["session"]

    def _unlocked(self) -> bool:
        data = self.central("get", WORKSPACES, session=self.session).data
        return bool(data["workspaces"][0]["unlocked"])

    def test_pass_before_the_password_is_refused(self):
        resp = self.entry_pass(self.session)
        assert resp.status_code == 403
        assert resp.data["password_required"] is True

    def test_wrong_password(self):
        resp = self.unlock(self.session, "wrong-password")
        assert resp.status_code == 401
        assert not self._unlocked()

    def test_right_password_unlocks(self):
        resp = self.unlock(self.session)
        assert resp.status_code == 200
        assert resp.data["workspaces"][0]["unlocked"] is True

    def test_unknown_workspace_fails_like_a_wrong_password(self):
        body = {
            "workspace": "0d3f6c1e-3a54-4d0c-9a0e-5a4a1c2b3d4e",
            "password": PASSWORD,
        }
        unknown = self.central("post", "/api/central/password/", body, self.session)
        wrong = self.unlock(self.session, "wrong-password")
        assert (unknown.status_code, unknown.data) == (wrong.status_code, wrong.data)

    def test_changing_the_password_locks_the_workspace_again(self):
        self.unlock(self.session)
        self.user.set_password("another-strong-password-77")
        self.user.save()
        assert not self._unlocked()
        assert self.entry_pass(self.session).status_code == 403

    def test_deactivating_the_account_locks_it(self):
        self.unlock(self.session)
        type(self.user).objects.filter(pk=self.user.pk).update(is_active=False)
        assert self.entry_pass(self.session).status_code == 403

    def test_passkey_only_account_cannot_be_unlocked(self):
        make_passkey(self.user)
        type(self.user).objects.filter(pk=self.user.pk).update(
            password_login_disabled=True
        )
        assert self.unlock(self.session).status_code == 401

    def test_five_wrong_passwords_lock_even_the_right_one(self):
        for _ in range(5):
            assert self.unlock(self.session, "wrong-password").status_code == 401
        assert self.unlock(self.session).status_code == 429
        assert not self._unlocked()

    def test_a_right_password_clears_the_count(self):
        for _ in range(4):
            self.unlock(self.session, "wrong-password")
        assert self.unlock(self.session).status_code == 200
        for _ in range(4):
            assert self.unlock(self.session, "wrong-password").status_code == 401

    def test_expired_session_is_refused(self):
        from datetime import timedelta

        from django.utils import timezone

        from tripaulx.central.models import CentralSession

        self.unlock(self.session)
        CentralSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert self.entry_pass(self.session).status_code == 401
