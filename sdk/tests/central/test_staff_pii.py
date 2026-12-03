"""Staff support entry: the actor is encrypted at rest and readable by staff."""

from django_tenants.utils import schema_context

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.central.models import EntryPass
from tripaulx.central.services.emails import email_index
from tripaulx.tenants.models import WorkspaceEvent

from .test_staff import STAFF, SUPPORT, StaffTestCase


class StaffPersonalDataTests(StaffTestCase):
    def test_the_pass_keeps_the_actor_encrypted_and_the_support_index(self):
        issued = self.ask()
        assert issued.status_code == 200, issued.data
        with schema_context("public"):
            entry = EntryPass.objects.get()
            assert entry.actor_email == STAFF
            assert entry.email == "" and entry.email_index == email_index(SUPPORT)
            assert entry.actor_email_index == email_index(STAFF)
            assert_encrypted(EntryPass, entry.pk, "actor_email", "issued_ip")
            assert_absent(EntryPass, "staff@", "support@")
            assert EntryPass.objects.filter(actor_email=STAFF.upper()).exists()

    def test_the_support_session_names_the_staff_member(self):
        resp = self.redeem(self.ask().data["entry_pass"])
        assert resp.status_code == 200, resp.data
        assert resp.data["staff_actor"] == STAFF

    def test_the_trail_is_encrypted_and_found_by_the_actor(self):
        self.redeem(self.ask().data["entry_pass"])
        with schema_context("public"):
            assert_absent(WorkspaceEvent, "staff@", "127.0.0.1")
            trail = WorkspaceEvent.objects.filter(actor_email=STAFF)
            assert {event.action for event in trail} == {
                "staff.entry_requested",
                "staff.entry",
            }
            event = trail.first()
            assert_encrypted(WorkspaceEvent, event.pk, "actor_email", "detail")
            assert event.ip_address == "127.0.0.1"
