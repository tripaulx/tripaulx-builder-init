"""``reindex_personal_data``: a new global pepper, indexes moved to it."""

from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.test import override_settings
from django_tenants.utils import schema_context

from tripaulx.central.models import EmailProof
from tripaulx.central.services import directory, proofs
from tripaulx.central.services.emails import email_index
from tripaulx.core.testing import TenantTestCase
from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit
from tripaulx.vault.pii import peppers

ANA = "ana@example.com"
OLD, NEW = peppers.generate_pepper(), peppers.generate_pepper()


def _pepper(current: str, *previous: str) -> override_settings:
    return override_settings(
        TRIPAULX={
            **settings.TRIPAULX,
            "PII_INDEX_PEPPER": current,
            "PII_PREVIOUS_INDEX_PEPPERS": previous,
        }
    )


def _reindex(*args: str) -> str:
    out = StringIO()
    call_command("reindex_personal_data", *args, stdout=out)
    return out.getvalue()


class GlobalReindexTests(TenantTestCase):
    def setUp(self):
        super().setUp()
        self.ana = self.make_user(ANA)
        with _pepper(OLD):
            proofs.record(self.ana, "test")
            with schema_context("public"):
                audit.record("test.event", schema="acme", actor_email=ANA)
                self.old = email_index(ANA)

    def test_global_reindex_moves_proofs_and_audit_to_the_new_pepper(self):
        with _pepper(NEW, OLD), schema_context("public"):
            new = email_index(ANA)
            assert new != self.old
            # Before the reindex the proof is only found by the old index.
            assert directory.proven_workspaces(new) == []
            output = _reindex("--global")
            assert "public: tpsdk_central.EmailProof: 1" in output
            assert "public: tpsdk_tenants.WorkspaceEvent: 1" in output
            assert EmailProof.objects.get().email_index == new
            assert WorkspaceEvent.objects.get().actor_email_index == new
            links = directory.proven_workspaces(new)
            assert [link.schema for link in links] == [self.tenant.schema_name]
            assert "0 row(s) reindexed" in _reindex("--global")

    def test_workspace_indexes_do_not_depend_on_the_global_pepper(self):
        with _pepper(NEW, OLD):
            output = _reindex("--schema", self.tenant.schema_name)
        assert "0 row(s) reindexed" in output
