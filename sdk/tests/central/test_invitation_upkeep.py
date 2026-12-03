"""Informative invitations: lockout, purge of the hints and their rebuild."""

from datetime import timedelta

from django.utils import timezone

from tripaulx.accounts.models import Invitation
from tripaulx.central.models import PendingInvitation
from tripaulx.central.personal_data import purge_invitations
from tripaulx.central.services.invitation_index import reindex_invitations

from .invitation_helpers import BASE, GUEST, INFORMATIVE, InvitationTestCase

LOCKING = {
    **INFORMATIVE,
    "CENTRAL_PASSWORD_MAX_FAILURES": 2,
    "CENTRAL_PASSWORD_WINDOW_SECONDS": 600,
}
NOWHERE = "00000000-0000-0000-0000-000000000000"


class InvitationLockoutTests(InvitationTestCase):
    tripaulx = LOCKING

    def test_misses_share_the_password_lockout(self):
        self.invite()
        session = self.prove(GUEST)["session"]
        for _ in range(2):
            assert self.accept(session, workspace=NOWHERE).status_code == 400
        locked = self.accept(session)
        assert locked.status_code == 429 and locked.data["code"] == "locked"

    def test_input_errors_do_not_count(self):
        self.invite()
        session = self.prove(GUEST)["session"]
        for _ in range(3):
            assert self.accept(session, tax_id="").status_code == 400
        assert self.accept(session).status_code == 200


class InvitationHintTests(InvitationTestCase):
    def test_purge_removes_expired_hints_only(self):
        self.invite()
        self.invite(email="other@example.com")
        PendingInvitation.objects.filter(invitation_id=str(self.first().pk)).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        assert purge_invitations(timezone.now(), dry_run=True) == 1
        assert purge_invitations(timezone.now(), dry_run=False) == 1
        assert PendingInvitation.objects.count() == 1

    def first(self) -> Invitation:
        return Invitation.objects.order_by("created_at").first()

    def test_rebuild_indexes_invitations_sent_before_the_switch(self):
        with self.settings(TRIPAULX=BASE):
            self.invite()
        assert not PendingInvitation.objects.exists()
        assert self.listed(self.prove(GUEST)["session"]) == []
        assert reindex_invitations() == 1
        assert len(self.listed(self.prove(GUEST)["session"])) == 1
        assert reindex_invitations() == 0

    def test_rebuild_drops_hints_of_closed_invitations(self):
        invitation = self.invite()
        Invitation.objects.filter(pk=invitation.pk).update(deleted_at=timezone.now())
        assert reindex_invitations() == 1
        assert not PendingInvitation.objects.exists()

    def test_rebuild_writes_nothing_in_link_mode(self):
        self.invite()
        PendingInvitation.objects.all().delete()
        with self.settings(TRIPAULX=BASE):
            assert reindex_invitations() == 0
        assert not PendingInvitation.objects.exists()


class RebuildRobustnessTests(InvitationTestCase):
    def test_a_missing_schema_is_never_read_and_a_failing_one_is_skipped(self):
        from unittest import mock

        from tripaulx.central.services import invitation_index

        self.invite()
        PendingInvitation.objects.all().delete()
        real = self.tenant.schema_name
        entered = []
        original = invitation_index._sync

        def spy(schema):
            entered.append(schema)
            if schema == "broken_schema":
                raise RuntimeError("boom")
            return original(schema)

        schemas = [real, "ghost_schema", "broken_schema"]
        exists = lambda schema: schema != "ghost_schema"  # noqa: E731
        with (
            mock.patch.object(
                invitation_index, "workspace_schemas", return_value=schemas
            ),
            mock.patch.object(invitation_index, "schema_exists", side_effect=exists),
            mock.patch.object(invitation_index, "_sync", side_effect=spy),
        ):
            assert reindex_invitations() == 1
        assert "ghost_schema" not in entered and "broken_schema" in entered
        assert PendingInvitation.objects.filter(workspace_schema=real).count() == 1
