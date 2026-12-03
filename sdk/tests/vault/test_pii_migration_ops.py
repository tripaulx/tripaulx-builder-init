"""Backfill of existing rows: encrypt, index, idempotent, reversible."""

from django.contrib.auth import get_user_model
from django.db import connection
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import index
from tripaulx.vault.pii.crypto import is_ciphertext
from tripaulx.vault.pii.migration_ops import (
    PersonalDataConflict,
    decrypt_model,
    encrypt_rows,
)


class _Apps:
    """Stands for the migration state: the real models are enough here."""

    def get_model(self, app_label, model_name):
        return get_user_model()


class _Editor:
    connection = connection


def make_legacy(user, email, first_name=""):
    """Put the row back as a release before encryption left it."""
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {get_user_model()._meta.db_table} SET email = %s, "
            "first_name = %s, email_index = '' WHERE id = %s",
            [email, first_name, user.pk],
        )


def raw(user, column):
    with connection.cursor() as cursor:
        table = get_user_model()._meta.db_table
        cursor.execute(f"SELECT {column} FROM {table} WHERE id = %s", [user.pk])
        return cursor.fetchone()[0]


class BackfillTests(TenantTestCase):
    def test_encrypts_and_indexes_legacy_rows_once(self):
        ana = self.make_user("placeholder-a@example.com")
        make_legacy(ana, "Ana@Example.com", "Ana")
        model = get_user_model()
        assert model.objects.filter(email__is_clear=True).count() == 1
        assert encrypt_rows(model, connection.schema_name) == 1
        assert is_ciphertext(raw(ana, "email")) and is_ciphertext(
            raw(ana, "first_name")
        )
        assert raw(ana, "email_index") == index.index("ana@example.com", "email")
        assert model.objects.get(email="ana@example.com").first_name == "Ana"
        assert encrypt_rows(model, connection.schema_name) == 0

    def test_e_mails_differing_only_by_case_abort_with_ids_only(self):
        ana = self.make_user("placeholder-a@example.com")
        other = self.make_user("placeholder-b@example.com")
        make_legacy(ana, "ana@example.com")
        make_legacy(other, "ANA@example.com")
        with pytest.raises(PersonalDataConflict) as exc:
            encrypt_rows(get_user_model(), connection.schema_name)
        message = str(exc.value)
        assert str(ana.pk) in message and str(other.pk) in message
        assert "ana@" not in message.lower()
        assert raw(ana, "email") == "ana@example.com"

    def test_reverse_writes_clear_values_back(self):
        ana = self.make_user("Ana@Example.com", first_name="Ana")
        decrypt_model("users", "User")(_Apps(), _Editor())
        assert raw(ana, "email") == "Ana@example.com"
        assert raw(ana, "first_name") == "Ana"
        assert get_user_model().objects.get(pk=ana.pk).email == "Ana@example.com"
