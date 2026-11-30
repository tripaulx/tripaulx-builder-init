"""Signals other apps rely on: a new password, a member turned off or on."""

from tripaulx.accounts import signals
from tripaulx.accounts.services import members, passwords

from .helpers import PASSWORD, AccountsTestCase


class SignalTests(AccountsTestCase):
    def _listen(self, signal):
        seen = []

        def receiver(sender, **kwargs):
            seen.append(kwargs)

        signal.connect(receiver, weak=False)
        self.addCleanup(signal.disconnect, receiver)
        return seen

    def test_changing_the_password_announces_it(self):
        user = self.verified_user()
        seen = self._listen(signals.password_changed)
        passwords.change_password(user, PASSWORD, "another-strong-password-77")
        assert [item["user"] for item in seen] == [user]

    def test_a_wrong_current_password_announces_nothing(self):
        user = self.verified_user()
        seen = self._listen(signals.password_changed)
        try:
            passwords.change_password(user, "wrong", "another-strong-password-77")
        except Exception:
            pass
        assert seen == []

    def test_deactivating_and_reactivating_a_member(self):
        owner = self.verified_user("owner@example.com", role="owner")
        member = self.verified_user("member@example.com")
        off = self._listen(signals.member_deactivated)
        on = self._listen(signals.member_reactivated)
        members.deactivate(owner, member)
        assert [(item["user"], item["actor"]) for item in off] == [(member, owner)]
        members.reactivate(owner, member)
        members.reactivate(owner, member)
        assert [(item["user"], item["actor"]) for item in on] == [(member, owner)]

    def test_resetting_the_password_announces_it_once(self):
        from django.core import mail

        from .helpers import code_from_mail

        user = self.verified_user()
        seen = self._listen(signals.password_changed)
        passwords.issue_reset(user.email)
        assert mail.outbox
        passwords.confirm_reset(
            user.email, code_from_mail(), "another-strong-password-77"
        )
        assert [item["user"].pk for item in seen] == [user.pk]
