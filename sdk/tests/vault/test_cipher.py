"""Values encrypted per workspace: round trip, binding, indexes, field."""

from django.db import connection
from django_tenants.utils import schema_context
import pytest

from tests.project.sample.models import Contact
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.models import WorkspaceKey
from tripaulx.vault.services import (
    VaultError,
    blind_index,
    cipher,
    decrypt,
    encrypt,
    keyring,
)

OTHER = "other_workspace"


class CipherTests(TenantTestCase):
    def test_round_trip_in_the_workspace(self):
        token = encrypt("12.345.678/0001-90")
        assert token.startswith("tv1.1.") and "12.345" not in token
        assert decrypt(token) == "12.345.678/0001-90"

    def test_empty_stays_empty(self):
        assert encrypt("") == "" and decrypt("") == "" and blind_index("") == ""

    def test_each_encryption_is_different(self):
        assert encrypt("same") != encrypt("same")

    def test_a_value_does_not_decrypt_in_another_workspace(self):
        token = encrypt("secret")
        with pytest.raises(VaultError):
            decrypt(token, schema=OTHER)

    def test_tampered_or_garbage_tokens_raise(self):
        token = encrypt("secret")
        with pytest.raises(VaultError):
            decrypt(token[:-4] + "AAAA")
        for garbage in ("plain text", "tv1.x.abc", "tv2.1.abc", "tv1.9.abc"):
            with pytest.raises(VaultError):
                decrypt(garbage)

    def test_blind_index_is_stable_here_and_different_elsewhere(self):
        here = blind_index("12345678000190")
        assert here == blind_index("12345678000190") and len(here) == 64
        assert here != blind_index("12345678000191")
        assert here != blind_index("12345678000190", schema=OTHER)

    def test_the_public_schema_has_no_key(self):
        connection.set_schema_to_public()
        try:
            with pytest.raises(VaultError):
                encrypt("x")
        finally:
            connection.set_tenant(self.tenant)

    def test_keys_are_stored_wrapped_never_in_clear(self):
        encrypt("x")
        row = WorkspaceKey.objects.get(workspace_schema=self.tenant.schema_name)
        keys = keyring.version(row.workspace_schema, row.version)
        assert keys.data_key not in bytes(row.wrapped_key)
        assert keys.pepper not in bytes(row.wrapped_pepper)
        assert len(keys.data_key) == len(keys.pepper) == 32

    def test_a_wrapped_key_moved_to_another_row_does_not_unwrap(self):
        encrypt("x")
        mine = WorkspaceKey.objects.get(workspace_schema=self.tenant.schema_name)
        WorkspaceKey.objects.create(
            workspace_schema=OTHER,
            version=1,
            wrapped_key=mine.wrapped_key,
            wrapped_pepper=mine.wrapped_pepper,
        )
        with pytest.raises(VaultError):
            keyring.version(OTHER, 1)


class FieldTests(TenantTestCase):
    def test_field_encrypts_at_rest_and_decrypts_on_read(self):
        contact = Contact.objects.create(
            document="12.345.678/0001-90", document_index=blind_index("12345678000190")
        )
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT document FROM sample_contact WHERE id = %s", [contact.pk]
            )
            stored = cursor.fetchone()[0]
        assert cipher.is_ciphertext(stored) and "345" not in stored
        assert Contact.objects.get(pk=contact.pk).document == "12.345.678/0001-90"

    def test_lookup_by_blind_index(self):
        Contact.objects.create(document="a", document_index=blind_index("123"))
        found = Contact.objects.filter(document_index=blind_index("123"))
        assert [c.document for c in found] == ["a"]

    def test_saving_twice_does_not_encrypt_twice(self):
        contact = Contact.objects.create(document="x")
        contact.save()
        assert Contact.objects.get(pk=contact.pk).document == "x"

    def test_empty_field(self):
        contact = Contact.objects.create()
        assert Contact.objects.get(pk=contact.pk).document == ""


def test_keys_need_a_workspace_schema():
    with schema_context("public"), pytest.raises(VaultError):
        keyring.ensure("public")
