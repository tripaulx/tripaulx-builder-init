"""Personal fields: encrypted at rest, clear in Python, indexes kept fresh."""

import datetime

from django import forms
from django.contrib.auth import get_user_model
from django.db import connection

from tests.project.sample.models import Dossier
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import index
from tripaulx.vault.pii.crypto import is_ciphertext


def stored(table, column, pk):
    """Return the raw value of one column, as the database holds it."""
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM {table} WHERE id = %s", [pk])
        return cursor.fetchone()[0]


class UserFieldTests(TenantTestCase):
    def test_email_and_names_are_ciphertexts_at_rest(self):
        user = self.make_user("Ana@Example.com", first_name="Ana", last_name="Souza")
        table = get_user_model()._meta.db_table
        for column in ("email", "first_name", "last_name"):
            raw = stored(table, column, user.pk)
            assert is_ciphertext(raw) and "Ana" not in raw and "Souza" not in raw
        assert stored(table, "email_index", user.pk) == index.index(
            "ana@example.com", "email"
        )
        again = get_user_model().objects.get(pk=user.pk)
        assert (again.email, again.first_name, again.last_name) == (
            "Ana@example.com",
            "Ana",
            "Souza",
        )

    def test_tax_id_is_normalized_encrypted_and_indexed(self):
        user = self.make_user(tax_id="529.982.247-25")
        assert user.tax_id == "52998224725"
        raw = stored(get_user_model()._meta.db_table, "tax_id", user.pk)
        assert is_ciphertext(raw) and "529" not in raw
        assert user.tax_id_index == index.index("52998224725", "tax_id")

    def test_birth_date_round_trip(self):
        user = self.make_user(birth_date=datetime.date(1990, 5, 17))
        raw = stored(get_user_model()._meta.db_table, "birth_date", user.pk)
        assert is_ciphertext(raw) and "1990" not in raw
        assert get_user_model().objects.get(pk=user.pk).birth_date == datetime.date(
            1990, 5, 17
        )
        other = self.make_user("b@example.com")
        assert stored(get_user_model()._meta.db_table, "birth_date", other.pk) is None

    def test_update_fields_refreshes_the_index(self):
        user = self.make_user("old@example.com")
        user.email = "new@example.com"
        user.save(update_fields=["email"])
        table = get_user_model()._meta.db_table
        assert stored(table, "email_index", user.pk) == index.index(
            "new@example.com", "email"
        )

    def test_form_fields(self):
        model = get_user_model()
        assert isinstance(model._meta.get_field("email").formfield(), forms.EmailField)
        name = model._meta.get_field("first_name").formfield()
        assert isinstance(name.widget, forms.TextInput) and name.max_length == 150
        birth = model._meta.get_field("birth_date").formfield()
        assert isinstance(birth, forms.DateField)

    def test_deconstruct_keeps_a_short_path_and_the_options(self):
        field = get_user_model()._meta.get_field("tax_id")
        _name, path, _args, kwargs = field.deconstruct()
        assert path == "tripaulx.vault.pii.fields.PersonalTextField"
        assert kwargs["index"] == "tax_id_index" and kwargs["normalize"] == "tax_id"
        index_field = get_user_model()._meta.get_field("email_index")
        _name, path, _args, kwargs = index_field.deconstruct()
        assert kwargs == {"source": "email", "purpose": "email"}


class TypedFieldTests(TenantTestCase):
    def test_json_and_date_round_trip(self):
        dossier = Dossier.objects.create(
            notes={"owner": "Ana", "ip": "203.0.113.7"},
            seen_on=datetime.date(2026, 1, 2),
        )
        raw = stored("sample_dossier", "notes", dossier.pk)
        assert is_ciphertext(raw) and "Ana" not in raw
        again = Dossier.objects.get(pk=dossier.pk)
        assert again.notes == {"owner": "Ana", "ip": "203.0.113.7"}
        assert again.seen_on == datetime.date(2026, 1, 2)

    def test_empty_values(self):
        dossier = Dossier.objects.create()
        assert stored("sample_dossier", "notes", dossier.pk) is None
        assert stored("sample_dossier", "seen_on", dossier.pk) == ""
        again = Dossier.objects.get(pk=dossier.pk)
        assert again.notes is None and again.seen_on is None and again.badge == ""

    def test_platform_scope_inside_a_workspace(self):
        dossier = Dossier.objects.create(badge="B-12")
        assert dossier.badge_index == index.index("B-12", "badge", "platform")
        assert dossier.badge_index != index.index("B-12", "badge")
        assert Dossier.objects.get(badge="b-12").pk == dossier.pk
