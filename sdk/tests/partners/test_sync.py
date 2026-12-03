"""Seats follow the member: a new password and a deactivation reach them."""

from django_tenants.utils import schema_context

from tests.accounts.helpers import PASSWORD
from tripaulx.accounts.services import members, passwords
from tripaulx.partners.models import Partner, PartnerSeat
from tripaulx.partners.services import seats

from .helpers import PartnerTestCase

ANA = "ana@example.com"
NEW = "another-strong-password-77"


class SyncTests(PartnerTestCase):
    def setUp(self):
        super().setUp()
        self.client_ws = self.client_workspace()
        self.ana = self.member(ANA)
        seats.grant(self.client_ws, self.ana, role="admin", actor=self.owner)

    def _checks(self, password: str) -> bool:
        account = self.account_in(self.client_ws, ANA)
        with schema_context(self.client_ws.workspace.schema_name):
            return bool(account.check_password(password))

    def test_a_new_password_reaches_the_seat(self):
        passwords.change_password(self.ana, PASSWORD, NEW)
        assert self._checks(NEW) and not self._checks(PASSWORD)
        assert self.account_in(self.client_ws, ANA).password == self.ana.password

    def test_a_reset_password_reaches_the_seat(self):
        from tests.accounts.helpers import code_from_mail

        passwords.issue_reset(ANA)
        passwords.confirm_reset(ANA, code_from_mail(), NEW)
        assert self._checks(NEW) and not self._checks(PASSWORD)

    def test_a_new_password_ends_the_sessions_of_the_seat(self):
        from tripaulx.accounts.models import AuthSession
        from tripaulx.accounts.services.tokens import refresh_for

        account = self.account_in(self.client_ws, ANA)
        with schema_context(self.client_ws.workspace.schema_name):
            refresh = refresh_for(account)
        passwords.change_password(self.ana, PASSWORD, NEW)
        with schema_context(self.client_ws.workspace.schema_name):
            session = AuthSession.objects.get(pk=refresh["sid"])
            assert session.revoked_reason == "password_changed"

    def test_deactivating_the_member_revokes_every_seat(self):
        second = self.client_workspace("Acme Two")
        seats.grant(second, self.ana, role="member", actor=self.owner)
        members.deactivate(self.owner, self.ana)
        assert not PartnerSeat.objects.filter(
            email=ANA, revoked_at__isnull=True
        ).exists()
        for client in (self.client_ws, second):
            assert not self.account_in(client, ANA).is_active

    def test_reactivating_the_member_does_not_bring_seats_back(self):
        members.deactivate(self.owner, self.ana)
        members.reactivate(self.owner, self.ana)
        assert not self.account_in(self.client_ws, ANA).is_active

    def test_a_revoked_seat_no_longer_follows_the_password(self):
        seats.revoke(PartnerSeat.objects.get(email=ANA), actor=self.owner)
        passwords.change_password(self.ana, PASSWORD, NEW)
        assert self._checks(PASSWORD) and not self._checks(NEW)

    def test_nothing_happens_outside_a_partner(self):
        Partner.objects.update(is_active=False)
        passwords.change_password(self.ana, PASSWORD, NEW)
        assert self._checks(PASSWORD)
        members.deactivate(self.owner, self.ana)
        assert self.account_in(self.client_ws, ANA).is_active
