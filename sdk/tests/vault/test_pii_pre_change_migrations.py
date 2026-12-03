"""From the schema before encryption: inet and jsonb columns, there and back.

The apps go back to their last migration before personal data (``inet`` IPs,
``jsonb`` details), so the clear values sit in the original column types.
Forward, the ``inet::text`` cast, the mask strip and the ``jsonb`` to text
conversion run before the encryption; back, the original types return.
"""

from datetime import timedelta
import json

from django.db import connection
from django.utils import timezone

from tests.migration_helpers import migrate
from tests.pii_helpers import assert_encrypted, raw_value
from tripaulx.accounts.models import TrustedDevice
from tripaulx.core.testing import TenantTestCase
from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit

IP = "203.0.113.5"


def column_type(model: type, column: str) -> str:
    """Return the PostgreSQL type of ``column`` in the current schema."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT data_type FROM information_schema.columns WHERE table_schema "
            "= %s AND table_name = %s AND column_name = %s",
            [connection.schema_name, model._meta.db_table, column],
        )
        return cursor.fetchone()[0]


def settle() -> None:
    """Check deferred constraints now: ``ALTER TABLE`` refuses pending ones.

    Back to ``DEFERRED`` afterwards, as in a real ``migrate``: staying
    ``IMMEDIATE`` would hide writes of the migrations that queue new events.
    """
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")


class AccountsPreChangeTests(TenantTestCase):
    def test_trusted_device_ip_goes_back_to_inet_and_forward_encrypted(self):
        device = TrustedDevice.objects.create(
            user=self.make_user(),
            token_hash="b" * 64,
            device_label="Laptop",
            ip_address=IP,
            expires_at=timezone.now() + timedelta(days=1),
        )
        settle()
        migrate(("tpsdk_accounts", "0002_invitation_full_name"))
        assert column_type(TrustedDevice, "ip_address") == "inet"
        assert str(raw_value(TrustedDevice, device.pk, "ip_address")) == IP
        assert raw_value(TrustedDevice, device.pk, "device_label") == "Laptop"
        migrate(("tpsdk_accounts", "0004_encrypt_personal_data"))
        assert column_type(TrustedDevice, "ip_address") == "text"
        assert_encrypted(TrustedDevice, device.pk, "ip_address", "device_label")
        assert TrustedDevice.objects.get(pk=device.pk).ip_address == IP


class AuditPreChangeTests(TenantTestCase):
    def test_event_detail_and_ip_go_back_to_jsonb_and_inet(self):
        connection.set_schema_to_public()
        self.addCleanup(connection.set_tenant, self.tenant)
        event = audit.record(
            "test.event",
            schema=self.tenant.schema_name,
            actor_email="ana@example.com",
            owner="Ana",
        )
        # A real trail row points at its workspace (a deferred foreign key):
        # the mask strip then queues trigger events before the new index.
        assert event.workspace_id is not None
        event.ip_address = IP
        event.save()
        settle()
        migrate(("tpsdk_tenants", "0003_workspace_event"))
        assert column_type(WorkspaceEvent, "detail") == "jsonb"
        assert column_type(WorkspaceEvent, "ip_address") == "inet"
        assert json.loads(raw_value(WorkspaceEvent, event.pk, "detail")) == {
            "owner": "Ana"
        }
        assert str(raw_value(WorkspaceEvent, event.pk, "ip_address")) == IP
        migrate(("tpsdk_tenants", "0005_encrypt_personal_data"))
        assert column_type(WorkspaceEvent, "detail") == "text"
        assert_encrypted(WorkspaceEvent, event.pk, "detail", "ip_address")
        again = WorkspaceEvent.objects.get(pk=event.pk)
        assert (again.detail, again.ip_address) == ({"owner": "Ana"}, IP)
        assert again.actor_email == "ana@example.com"
