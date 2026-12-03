"""Revoking is a conditional update: a race lost to an acceptance is a 404."""

from unittest import mock

from django.utils import timezone
import pytest

from tripaulx.accounts.models import Invitation, Role
from tripaulx.accounts.services import invitations
from tripaulx.accounts.services.errors import NotFound
from tripaulx.accounts.signals import invitation_closed

from .helpers import AccountsTestCase

PENDING = "tripaulx.accounts.services.invitations.issue.pending"


class RevokeRaceTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.owner = self.verified_user("owner@example.com", role=Role.OWNER)
        self.invitation = invitations.create(
            self.owner, "new@example.com", "member", origin="http://x", workspace="A"
        )
        self.closed = []

        def record(sender, invitation, reason, **kwargs):
            self.closed.append(reason)

        invitation_closed.connect(record, weak=False, dispatch_uid="test-revoke-race")
        self.addCleanup(invitation_closed.disconnect, dispatch_uid="test-revoke-race")

    def test_revoke_after_an_acceptance_changes_nothing(self):
        accepted = timezone.now()
        Invitation.objects.filter(pk=self.invitation.pk).update(accepted_at=accepted)
        # The revoking request read the invitation before it was accepted.
        stale = Invitation.all_objects.filter(pk=self.invitation.pk)
        with mock.patch(PENDING, return_value=stale), pytest.raises(NotFound):
            invitations.revoke(self.invitation.pk)
        row = Invitation.all_objects.get(pk=self.invitation.pk)
        assert row.deleted_at is None and row.accepted_at == accepted
        assert self.closed == []

    def test_a_second_revoke_is_a_404_and_one_signal(self):
        stale = Invitation.all_objects.filter(pk=self.invitation.pk)
        invitations.revoke(self.invitation.pk)
        with mock.patch(PENDING, return_value=stale), pytest.raises(NotFound):
            invitations.revoke(self.invitation.pk)
        assert self.closed == ["revoked"]
        assert Invitation.all_objects.get(pk=self.invitation.pk).deleted_at
