"""A tax id another user holds is a form error, never a failed save."""

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
import pytest

from tripaulx.accounts.admin.user import TripaulxUserAdmin

from .helpers import AccountsTestCase

CPF = "529.982.247-25"


class TaxIdUniqueTests(AccountsTestCase):
    def test_full_clean_refuses_a_tax_id_in_use(self):
        self.make_user("ana@example.com", tax_id=CPF)
        bia = self.make_user("bia@example.com")
        bia.tax_id = "52998224725"
        with pytest.raises(ValidationError) as caught:
            bia.full_clean()
        assert "tax_id" in caught.value.message_dict
        bia.tax_id = ""
        bia.full_clean(exclude=["password"])

    def test_the_admin_change_form_shows_the_error(self):
        model = get_user_model()
        self.make_user("ana@example.com", tax_id=CPF)
        bia = self.make_user("bia@example.com")
        admin = TripaulxUserAdmin(model, AdminSite())
        form_class = admin.get_form(None, bia, change=True, fields=["email", "tax_id"])
        form = form_class({"email": bia.email, "tax_id": CPF}, instance=bia)
        assert not form.is_valid() and "tax_id" in form.errors

    def test_own_tax_id_is_not_a_clash(self):
        ana = self.make_user("ana@example.com", tax_id=CPF)
        manager = get_user_model()._default_manager
        assert not manager.value_taken("tax_id", CPF, exclude_pk=ana.pk)
        assert manager.value_taken("tax_id", CPF)


class DatabaseDefaultTests(AccountsTestCase):
    def test_new_columns_have_a_database_default(self):
        table = get_user_model()._meta.db_table
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT column_name, column_default FROM information_schema.columns "
                "WHERE table_schema = %s AND table_name = %s",
                [connection.schema_name, table],
            )
            defaults = dict(cursor.fetchall())
        for column in ("email_index", "tax_id_index", "display_name", "tax_id"):
            assert defaults[column] is not None, column
