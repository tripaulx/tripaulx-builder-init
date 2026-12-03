"""Informative invitations in the central list: who sees them, and until when."""

from datetime import timedelta

from django.core import mail
from django.utils import timezone

from tests.pii_helpers import raw_rows
from tripaulx.accounts.models import Invitation
from tripaulx.accounts.services import invitations
from tripaulx.central.models import PendingInvitation

from .helpers import EMAIL
from .invitation_helpers import BASE, GUEST, InvitationTestCase


class InvitationListingTests(InvitationTestCase):
    def test_listed_after_the_code_proof_with_the_invitation_data(self):
        invitation = self.invite(role="admin", full_name="Bia Souza")
        data = self.prove(GUEST)
        assert data["workspaces"] == [
            {
                "id": self.workspace_id,
                "name": self.tenant.name,
                "url": data["workspaces"][0]["url"],
                "unlocked": False,
                "passkey": False,
                "role": "admin",
                "invitation": {
                    "expires_at": invitation.expires_at,
                    "full_name": "Bia Souza",
                },
            }
        ]
        assert self.listed(data["session"])[0]["role"] == "admin"

    def test_an_invited_address_gets_the_code(self):
        self.invite()
        mail.outbox = []
        quiet = {**self.tripaulx, "CENTRAL_UNKNOWN_SENDS_PER_HOUR": 0}
        with self.settings(TRIPAULX=quiet):
            self.central("post", "/api/central/start/", {"email": GUEST})
        assert [message.to for message in mail.outbox] == [[GUEST]]

    def test_only_the_invited_e_mail_sees_it(self):
        self.invite()
        assert self.listed(self.prove(EMAIL)["session"]) == []
        assert self.listed(self.prove("other@example.com")["session"]) == []

    def test_no_session_no_list(self):
        self.invite()
        assert self.central("get", "/api/central/workspaces/").status_code == 401

    def test_revoked_invitation_disappears(self):
        invitation = self.invite()
        session = self.prove(GUEST)["session"]
        invitations.revoke(invitation.pk)
        assert self.listed(session) == []
        assert not PendingInvitation.objects.exists()

    def test_expired_invitation_disappears_even_with_its_row(self):
        self.invite()
        session = self.prove(GUEST)["session"]
        Invitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert self.listed(session) == []

    def test_a_replaced_invitation_leaves_one_row(self):
        self.invite(role="member")
        self.invite(role="admin")
        assert PendingInvitation.objects.count() == 1
        assert self.listed(self.prove(GUEST)["session"])[0]["role"] == "admin"

    def test_a_stale_row_never_lists_another_e_mail(self):
        invitation = self.invite()
        Invitation.objects.filter(pk=invitation.pk).update(email="someone@example.com")
        assert self.listed(self.prove(GUEST)["session"]) == []

    def test_an_inactive_workspace_is_not_listed(self):
        self.invite()
        self.tenant.__class__.objects.filter(pk=self.tenant.pk).update(is_active=False)
        assert self.listed(self.prove(GUEST)["session"]) == []

    def test_a_member_keeps_the_normal_entry(self):
        invitation = self.invite()
        self.make_user(email=GUEST)
        assert self.listed(self.prove(GUEST)["session"]) == []
        assert Invitation.objects.filter(pk=invitation.pk).exists()

    def test_the_row_keeps_no_address(self):
        self.invite()
        rows = raw_rows(PendingInvitation)
        assert len(rows) == 1 and GUEST not in str(rows)

    def test_link_mode_indexes_and_lists_nothing(self):
        with self.settings(TRIPAULX=BASE):
            self.invite()
            assert not PendingInvitation.objects.exists()
            assert self.listed(self.prove(GUEST)["session"]) == []
