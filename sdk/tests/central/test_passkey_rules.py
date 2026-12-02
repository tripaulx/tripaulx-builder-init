"""What a passkey unlock opens, and what closes it, in subdomain and path mode."""

from tripaulx.accounts.models import TotpDevice, WebAuthnCredential
from tripaulx.accounts.services import totp
from tripaulx.central.models import EntryPass

from .helpers import ENTER, FORGET, WORKSPACES
from .passkey_helpers import PATH, SUBDOMAIN, PasskeyTestCase


class UnlockRules:
    """Every rule of a passkey unlock; the subclasses pick the routing mode."""

    def setUp(self):
        super().setUp()
        self.session = self.prove()["session"]

    def _passkey_only(self):
        type(self.user).objects.filter(pk=self.user.pk).update(
            password_login_disabled=True
        )

    def test_a_passkey_only_account_enters_and_switches(self):
        self._passkey_only()
        assert self.unlock(self.session).status_code == 401
        assert self.passkey_unlock(self.session).status_code == 200
        resp = self.enter_with(self.session)
        assert resp.status_code == 200, resp.data
        assert resp.data["user"]["email"] == self.user.email
        assert "access" in resp.data and "refresh" in resp.data
        assert self.enter_with(self.session).status_code == 200

    def test_the_pass_records_the_passkey(self):
        self.passkey_unlock(self.session)
        self.central("post", ENTER, {"workspace": self.workspace_id}, self.session)
        entry = EntryPass.objects.get()
        assert entry.method == EntryPass.Method.PASSKEY
        assert entry.credential_id == self.key.credential_id

    def test_failed_passkeys_lock_like_wrong_passwords(self):
        for _ in range(5):
            assert self.passkey_unlock(self.session, ok=False).status_code == 401
        assert self.options(self.session).status_code == 429
        assert self.verify(self.session)[0].status_code == 429
        assert self.unlock(self.session).status_code == 429
        assert not self.unlocked(self.session)

    def test_passwords_and_passkeys_share_the_count(self):
        for _ in range(3):
            self.unlock(self.session, "wrong-password")
        for _ in range(2):
            self.passkey_unlock(self.session, ok=False)
        assert self.options(self.session).status_code == 429

    def test_a_passkey_unlock_clears_the_count(self):
        for _ in range(4):
            self.unlock(self.session, "wrong-password")
        assert self.passkey_unlock(self.session).status_code == 200
        for _ in range(4):
            assert self.unlock(self.session, "wrong-password").status_code == 401

    def test_removing_the_passkey_locks_the_workspace(self):
        self.passkey_unlock(self.session)
        WebAuthnCredential.objects.filter(pk=self.key.pk).delete()
        assert not self.unlocked(self.session)
        body = {"workspace": self.workspace_id}
        assert self.central("post", ENTER, body, self.session).status_code == 403

    def test_a_soft_deleted_passkey_locks_it_too(self):
        self.passkey_unlock(self.session)
        self.key.delete()
        assert not self.unlocked(self.session)

    def test_a_pass_dies_with_the_passkey(self):
        self.passkey_unlock(self.session)
        body = {"workspace": self.workspace_id}
        raw = self.central("post", ENTER, body, self.session).data["entry_pass"]
        self.key.delete(hard=True)
        assert self.redeem_here(raw).status_code == 401

    def test_deactivating_the_account_locks_it(self):
        self.passkey_unlock(self.session)
        type(self.user).objects.filter(pk=self.user.pk).update(is_active=False)
        listed = self.central("get", WORKSPACES, session=self.session).data
        assert listed["workspaces"] == []
        body = {"workspace": self.workspace_id}
        assert self.central("post", ENTER, body, self.session).status_code == 403

    def test_changing_the_email_locks_it(self):
        self.passkey_unlock(self.session)
        type(self.user).objects.filter(pk=self.user.pk).update(
            email="moved@example.com"
        )
        body = {"workspace": self.workspace_id}
        assert self.central("post", ENTER, body, self.session).status_code == 403

    def test_a_new_password_keeps_a_passkey_unlock(self):
        self.passkey_unlock(self.session)
        self.user.set_password("another-strong-password-77")
        self.user.save()
        assert self.unlocked(self.session)

    def test_signing_out_forgets_the_unlock(self):
        self.passkey_unlock(self.session)
        assert self.central("post", FORGET, session=self.session).status_code == 204
        session = self.prove()["session"]
        assert not self.unlocked(session)

    def test_the_passkey_is_the_second_factor(self):
        secret = totp.begin_setup(self.user).secret
        totp.confirm_setup(self.user, totp.code_at(secret))
        TotpDevice.objects.filter(user=self.user).update(last_step=0)
        self.passkey_unlock(self.session)
        resp = self.enter_with(self.session)
        assert resp.status_code == 200, resp.data
        assert "mfa_required" not in resp.data and "access" in resp.data


class SubdomainUnlockTests(UnlockRules, PasskeyTestCase):
    tripaulx = SUBDOMAIN


class PathUnlockTests(UnlockRules, PasskeyTestCase):
    tripaulx = PATH
