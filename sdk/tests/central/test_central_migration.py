"""The data migration moves central rows written in clear to their global index."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

from tests.migration_helpers import historical, migrate, update_raw
from tests.pii_helpers import assert_absent, assert_encrypted, raw_value
from tripaulx.central.models import CentralCode, CentralSession, EmailProof, EntryPass
from tripaulx.central.services import directory
from tripaulx.central.services.emails import email_index

from .helpers import EMAIL, CentralTestCase

BEFORE = ("tpsdk_central", "0005_personal_data")
AFTER = ("tpsdk_central", "0006_encrypt_personal_data")
LATER = timezone.now() + timedelta(hours=1)


class CentralDataMigrationTests(CentralTestCase):
    def _legacy_rows(self) -> dict[type, object]:
        EmailProof.objects.all().delete()
        proof = EmailProof.objects.create(
            workspace_schema=self.tenant.schema_name,
            user_id=str(self.user.pk),
            email="Jane@Example.com",
            via="code",
        )
        code = CentralCode.objects.create(
            email=EMAIL, code_hash="a" * 64, expires_at=LATER
        )
        # Later migrations add columns: write rows as 0005 knew them.
        session = historical(BEFORE, "tpsdk_central.CentralSession").objects.create(
            token_hash="b" * 64, email=EMAIL, expires_at=LATER
        )
        update_raw(CentralSession, session.pk, issued_ip="203.0.113.9")
        update_raw(CentralSession, session.pk, user_agent="Agent/1.0 (laptop)")
        entry = historical(BEFORE, "tpsdk_central.EntryPass").objects.create(
            token_hash="c" * 64,
            target_schema=self.tenant.schema_name,
            user_id=str(self.user.pk),
            email=EMAIL,
            expires_at=LATER,
        )
        return {
            EmailProof: proof.pk,
            CentralCode: code.pk,
            CentralSession: session.pk,
            EntryPass: entry.pk,
        }

    def test_e_mails_become_indexes_and_the_directory_finds_old_proofs(self):
        connection.set_schema_to_public()
        try:
            migrate(BEFORE)
            rows = self._legacy_rows()
            migrate(AFTER)
            for model, pk in rows.items():
                assert raw_value(model, pk, "email") == ""
                assert raw_value(model, pk, "email_index") == email_index(EMAIL)
                assert_absent(model, "jane", "203.0.113.9", "laptop")
            assert_encrypted(CentralSession, rows[CentralSession], "issued_ip")
            sessions = historical(AFTER, "tpsdk_central.CentralSession").objects
            assert sessions.get().issued_ip == "203.0.113.9"
            links = directory.proven_workspaces(email_index(EMAIL))
            assert [link.schema for link in links] == [self.tenant.schema_name]
        finally:
            connection.set_tenant(self.tenant)

    def test_the_reverse_keeps_indexes_and_writes_the_ip_back(self):
        connection.set_schema_to_public()
        try:
            migrate(BEFORE)
            rows = self._legacy_rows()
            migrate(AFTER)
            migrate(BEFORE)
            pk = rows[CentralSession]
            assert raw_value(CentralSession, pk, "issued_ip") == "203.0.113.9"
            assert raw_value(CentralSession, pk, "email") == ""
            assert raw_value(CentralSession, pk, "email_index") == email_index(EMAIL)
        finally:
            connection.set_tenant(self.tenant)
