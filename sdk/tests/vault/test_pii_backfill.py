"""``encrypt_personal_data``: encrypt what is left in clear, check, re-encrypt."""

from io import StringIO

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import CommandError, call_command
from django.db import connection
from django_tenants.utils import schema_context
import pytest

from tests.migration_helpers import update_raw
from tests.pii_helpers import raw_value
from tripaulx.central.models import CentralCode
from tripaulx.central.services.emails import email_index
from tripaulx.core.testing import TenantTestCase
from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit
from tripaulx.vault.services import keyring, personal_data

ANA = "ana@example.com"


class BackfillTests(TenantTestCase):
    def setUp(self):
        super().setUp()
        self.schemas = ["--schema", "public", "--schema", self.tenant.schema_name]
        self.ana = self.make_user(ANA)
        update_raw(get_user_model(), self.ana.pk, email=ANA, email_index="")
        LogEntry.objects.create(
            user=self.ana,
            content_type=ContentType.objects.get_for_model(get_user_model()),
            object_id=str(self.ana.pk),
            object_repr=ANA,
            action_flag=CHANGE,
        )
        with schema_context("public"):
            event = audit.record("test.event", schema="acme", actor_email=ANA)
            update_raw(WorkspaceEvent, event.pk, actor_email=ANA, actor_email_index="")
            self.event = event
            CentralCode.objects.create(
                email=ANA, code_hash="a" * 64, expires_at=event.created_at
            )

    def run_command(self, *args: str) -> str:
        out = StringIO()
        call_command("encrypt_personal_data", *args, *self.schemas, stdout=out)
        return out.getvalue()

    def test_check_reports_what_is_left_and_fails(self):
        found = personal_data.check(self.tenant.schema_name, personal_data.TENANT)
        assert found["users.User (clear)"] == 1
        assert found["users.User (unindexed)"] == 1
        assert found["admin.LogEntry (clear)"] == 1
        with pytest.raises(CommandError):
            self.run_command("--check")

    def test_pending_encrypts_every_schema_once(self):
        output = self.run_command("--pending")
        assert "public: tpsdk_central.CentralCode.email: 1" in output
        assert "public: tpsdk_tenants.WorkspaceEvent: 1" in output
        user = get_user_model()
        assert raw_value(user, self.ana.pk, "email").startswith("tv2.")
        assert user.objects.get(email=ANA).pk == self.ana.pk
        entry = LogEntry.objects.get()
        assert entry.object_repr == f"user #{self.ana.pk}"
        with schema_context("public"):
            assert WorkspaceEvent.objects.get(actor_email=ANA).pk == self.event.pk
            code = CentralCode.objects.get()
            assert (code.email, code.email_index) == ("", email_index(ANA))
        assert "0 row(s)" in self.run_command()
        assert "0 row(s) left to fix" in self.run_command("--check")

    def test_reencrypt_moves_values_to_the_new_key_version(self):
        self.run_command()
        schema = self.tenant.schema_name
        with schema_context("public"):
            keyring.rotate(schema)
        assert raw_value(get_user_model(), self.ana.pk, "email").startswith("tv2.1.")
        self.run_command("--reencrypt")
        assert raw_value(get_user_model(), self.ana.pk, "email").startswith("tv2.2.")
        connection.set_tenant(self.tenant)
        assert get_user_model().objects.get(pk=self.ana.pk).email == ANA
