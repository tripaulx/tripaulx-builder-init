"""Seats: granting, revoking and bringing back a member's account in a client."""

from django_tenants.utils import schema_context

from tests.accounts.helpers import PASSWORD
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.partners.models import PartnerSeat
from tripaulx.tenants.models import WorkspaceEvent

from .helpers import PartnerTestCase, seats_url

ANA = "ana@example.com"


class SeatTests(PartnerTestCase):
    def setUp(self):
        super().setUp()
        self.client_ws = self.client_workspace()
        self.ana = self.member(ANA)

    def _grant(self, member=None, role: str = "admin"):
        body = {"member": str((member or self.ana).pk), "role": role}
        client = self.api_client(self.owner)
        return client.post(seats_url(self.client_ws), body, format="json")

    def _revoke(self, seat_id):
        return self.api_client(self.owner).delete(seats_url(self.client_ws, seat_id))

    def test_granting_creates_the_account_with_the_members_password_record(self):
        resp = self._grant()
        assert resp.status_code == 201, resp.data
        assert (resp.data["email"], resp.data["role"]) == (ANA, "admin")
        account = self.account_in(self.client_ws, ANA)
        assert account.is_active and account.role == "admin"
        assert account.password == self.ana.password
        with schema_context(self.client_ws.workspace.schema_name):
            assert account.check_password(PASSWORD)

    def test_seats_are_listed(self):
        self._grant()
        data = self.api_client(self.owner).get(seats_url(self.client_ws)).data
        assert sorted(seat["email"] for seat in data["seats"]) == [
            ANA,
            self.owner.email,
        ]

    def test_one_active_seat_per_person(self):
        self._grant()
        assert self._grant().status_code == 400

    def test_member_without_a_proven_e_mail(self):
        guest = self.member("guest@example.com", proven=False)
        assert self._grant(guest).status_code == 400
        assert self.account_in(self.client_ws, "guest@example.com") is None

    def test_deactivated_member(self):
        type(self.ana).objects.filter(pk=self.ana.pk).update(is_active=False)
        assert self._grant().status_code == 400

    def test_unknown_member_or_role(self):
        client = self.api_client(self.owner)
        url = seats_url(self.client_ws)
        assert client.post(url, {"member": "999999"}, format="json").status_code == 404
        body = {"member": str(self.ana.pk), "role": "boss"}
        assert client.post(url, body, format="json").status_code == 400

    def test_someone_who_joined_the_client_on_their_own_is_left_alone(self):
        from django.contrib.auth import get_user_model

        with schema_context(self.client_ws.workspace.schema_name):
            get_user_model().objects.create_user(email=ANA, password="their-own-pw-31")
        assert self._grant().status_code == 400
        assert self.account_in(self.client_ws, ANA).password != self.ana.password

    def test_revoking_deactivates_the_account_and_ends_its_sessions(self):
        seat_id = self._grant().data["id"]
        account = self.account_in(self.client_ws, ANA)
        schema = self.client_ws.workspace.schema_name
        with schema_context(schema):
            refresh = refresh_for(account)
        assert self._revoke(seat_id).status_code == 204
        with schema_context(schema):
            from tripaulx.accounts.models import AuthSession

            session = AuthSession.objects.get(pk=refresh["sid"])
            assert session.revoked_reason == "deactivated"
        assert not self.account_in(self.client_ws, ANA).is_active
        seat = PartnerSeat.objects.get(pk=seat_id)
        assert seat.revoked_at and seat.revoked_by_email == self.owner.email
        assert self._revoke(seat_id).status_code == 404

    def test_the_only_owner_seat_cannot_be_revoked(self):
        owner_seat = PartnerSeat.objects.get(email=self.owner.email)
        assert self._revoke(owner_seat.pk).status_code == 400
        assert self.account_in(self.client_ws, self.owner.email).is_active

    def test_with_another_owner_the_first_one_can_leave(self):
        assert self._grant(role="owner").status_code == 201
        owner_seat = PartnerSeat.objects.get(email=self.owner.email)
        assert self._revoke(owner_seat.pk).status_code == 204

    def test_granting_again_brings_the_same_account_back(self):
        first = self._grant().data["id"]
        before = self.account_in(self.client_ws, ANA).pk
        self._revoke(first)
        assert self._grant(role="member").status_code == 201
        account = self.account_in(self.client_ws, ANA)
        assert (account.pk, account.is_active, account.role) == (before, True, "member")
        assert PartnerSeat.objects.filter(email=ANA).count() == 2

    def test_grants_and_revocations_are_audited(self):
        self._revoke(self._grant().data["id"])
        schema = self.client_ws.workspace.schema_name
        trail = WorkspaceEvent.objects.filter(workspace_schema=schema)
        # The detail is encrypted: it is read in Python, never queried.
        grants = trail.filter(action="partner.seat_granted")
        (granted,) = [event for event in grants if event.detail.get("email") == ANA]
        (revoked,) = trail.filter(action="partner.seat_revoked")
        assert revoked.detail["email"] == ANA
        assert granted.detail["role"] == "admin"
        assert granted.actor_email == revoked.actor_email == self.owner.email
