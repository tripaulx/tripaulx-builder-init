"""Data migrations encrypt rows written before encryption, and reverse cleanly."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from tests.migration_helpers import historical, migrate, settle, update_raw
from tests.pii_helpers import assert_encrypted, raw_value
from tripaulx.accounts.models import Invitation, TrustedDevice
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import index
from tripaulx.vault.pii.crypto import is_ciphertext

USERS_BEFORE = ("users", "0003_personal_data")
USERS_AFTER = ("users", "0004_encrypt_personal_data")
ACCOUNTS_BEFORE = ("tpsdk_accounts", "0003_personal_data")
ACCOUNTS_AFTER = ("tpsdk_accounts", "0004_encrypt_personal_data")


class UserDataMigrationTests(TenantTestCase):
    def test_reverse_writes_clear_values_and_forward_encrypts_them(self):
        model = get_user_model()
        ana = self.make_user("Ana@Example.com", first_name="Ana")
        migrate(USERS_BEFORE)
        assert raw_value(model, ana.pk, "email") == "Ana@example.com"
        assert raw_value(model, ana.pk, "first_name") == "Ana"
        bob = self.make_user("placeholder@example.com")
        update_raw(model, bob.pk, email="Bob@Example.com", last_name="Silva")
        update_raw(model, bob.pk, email_index="")
        migrate(USERS_AFTER)
        for person in (ana, bob):
            assert_encrypted(model, person.pk, "email")
        assert is_ciphertext(raw_value(model, bob.pk, "last_name"))
        stored = raw_value(model, bob.pk, "email_index")
        assert stored == index.index("bob@example.com", "email")
        found = model.objects.get(email="BOB@example.com")
        assert (found.pk, found.last_name) == (bob.pk, "Silva")
        assert found.check_password("test-password")

    def test_running_it_again_changes_nothing(self):
        from tripaulx.vault.pii.migration_ops import encrypt_rows

        ana = self.make_user("ana@example.com")
        migrate(USERS_BEFORE)
        migrate(USERS_AFTER)
        before = raw_value(get_user_model(), ana.pk, "email")
        assert encrypt_rows(get_user_model(), self.tenant.schema_name) == 0
        assert raw_value(get_user_model(), ana.pk, "email") == before


class AccountsDataMigrationTests(TenantTestCase):
    def _invitation(self) -> Invitation:
        return Invitation.objects.create(
            email="Guest@Example.com",
            full_name="Guest Person",
            token_hash="a" * 64,
            expires_at=timezone.now() + timedelta(days=1),
        )

    def test_invitations_and_devices_round_trip(self):
        invitation = self._invitation()
        device = TrustedDevice.objects.create(
            user=self.make_user(),
            token_hash="b" * 64,
            device_label="Ana's phone",
            ip_address="203.0.113.5",
            user_agent="Agent/1.0",
            expires_at=timezone.now() + timedelta(days=1),
        )
        settle()
        migrate(ACCOUNTS_BEFORE)
        assert raw_value(Invitation, invitation.pk, "email") == "Guest@Example.com"
        assert raw_value(TrustedDevice, device.pk, "ip_address") == "203.0.113.5"
        update_raw(Invitation, invitation.pk, email_index="")
        migrate(ACCOUNTS_AFTER)
        assert_encrypted(Invitation, invitation.pk, "email", "full_name")
        assert_encrypted(TrustedDevice, device.pk, "device_label", "ip_address")
        assert Invitation.objects.get(email="guest@example.com").pk == invitation.pk
        devices = historical(ACCOUNTS_AFTER, "tpsdk_accounts.TrustedDevice").objects
        assert devices.get().ip_address == "203.0.113.5"
