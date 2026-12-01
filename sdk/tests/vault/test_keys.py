"""Rotation, master keys and the commands around them."""

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.vault import master
from tripaulx.vault.models import WorkspaceKey
from tripaulx.vault.services import VaultError, blind_index, decrypt, encrypt, keyring

BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
KEY_A = master.generate_master_key()
KEY_B = master.generate_master_key()


class RotationTests(TenantTestCase):
    def test_rotation_keeps_old_values_readable_and_indexes_stable(self):
        old = encrypt("before")
        index = blind_index("123")
        row = keyring.rotate(self.tenant.schema_name)
        assert row.version == 2
        new = encrypt("after")
        assert new.startswith("tv1.2.") and old.startswith("tv1.1.")
        assert decrypt(old) == "before" and decrypt(new) == "after"
        assert blind_index("123") == index
        active = WorkspaceKey.objects.filter(workspace_schema=self.tenant.schema_name)
        assert list(
            active.filter(is_active=True).values_list("version", flat=True)
        ) == [2]

    def test_command_rotates(self):
        encrypt("x")
        call_command(
            "rotate_workspace_key", "--schema", self.tenant.schema_name, verbosity=0
        )
        connection.set_tenant(self.tenant)
        assert encrypt("y").startswith("tv1.2.")


class MasterKeyTests(TenantTestCase):
    def test_changing_the_master_key_with_the_old_one_kept(self):
        with override_settings(TRIPAULX={**BASE, "VAULT_MASTER_KEY": KEY_A}):
            token = encrypt("secret")
        keyring._CACHE.clear()
        moved = {
            **BASE,
            "VAULT_MASTER_KEY": KEY_B,
            "VAULT_PREVIOUS_MASTER_KEYS": (KEY_A,),
        }
        with override_settings(TRIPAULX=moved):
            assert decrypt(token) == "secret"
            assert keyring.rewrap_all() == 1
            assert keyring.rewrap_all() == 0
        with override_settings(TRIPAULX={**BASE, "VAULT_MASTER_KEY": KEY_B}):
            assert decrypt(token) == "secret"

    def test_without_the_old_master_key_nothing_unwraps(self):
        with override_settings(TRIPAULX={**BASE, "VAULT_MASTER_KEY": KEY_A}):
            token = encrypt("secret")
        keyring._CACHE.clear()
        with override_settings(TRIPAULX={**BASE, "VAULT_MASTER_KEY": KEY_B}):
            with pytest.raises(VaultError):
                decrypt(token)

    def test_master_key_validation(self):
        master.validate_master_key(KEY_A)
        for bad in ("", "not-base64!!", "c2hvcnQ="):
            with pytest.raises(ImproperlyConfigured):
                master.validate_master_key(bad)


class WorkspaceCreationTests(TenantTestCase):
    def test_a_new_workspace_gets_its_key(self):
        from tripaulx.tenants.models import Workspace
        from tripaulx.vault.services.keyring import on_workspace_created

        workspace = Workspace(schema_name="acme_new", name="Acme New")
        on_workspace_created(sender=Workspace, workspace=workspace)
        assert WorkspaceKey.objects.filter(workspace_schema="acme_new").count() == 1

    def test_a_rolled_back_key_is_never_cached(self):
        from django.db import transaction

        keyring._CACHE.clear()
        try:
            with transaction.atomic():
                encrypt("x", schema="rolled_back")
                raise RuntimeError
        except RuntimeError:
            pass
        assert not any(slot[0] == "rolled_back" for slot in keyring._CACHE)
        token = encrypt("y", schema="rolled_back")
        keyring._CACHE.clear()
        assert decrypt(token, schema="rolled_back") == "y"


def test_generate_command_prints_a_valid_key(capsys):
    call_command("generate_vault_key")
    line = capsys.readouterr().out.splitlines()[0]
    master.validate_master_key(line.split("=", 1)[1])
