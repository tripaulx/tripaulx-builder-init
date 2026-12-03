"""Lookups on personal fields go through the index or fail loudly."""

from django.contrib.auth import get_user_model
from django.core.exceptions import FieldError
from django.db import connection
from django.db.models import F
import pytest

from tripaulx.accounts.models import TrustedDevice
from tripaulx.core.testing import TenantTestCase


class LookupTests(TenantTestCase):
    def setUp(self):
        self.ana = self.make_user("Ana@Example.com", first_name="Ana")
        self.bia = self.make_user("bia@example.com")
        self.users = get_user_model().objects

    def test_exact_and_iexact_ignore_case(self):
        assert self.users.get(email="ana@example.COM") == self.ana
        assert self.users.get(email__iexact=" ANA@example.com") == self.ana
        assert not self.users.filter(email="ana@example.org").exists()

    def test_in_and_exclude(self):
        found = self.users.filter(email__in=["ANA@example.com", "bia@EXAMPLE.com"])
        assert set(found) == {self.ana, self.bia}
        assert list(self.users.exclude(email="ana@example.com")) == [self.bia]
        assert list(self.users.filter(email__in=[])) == []

    def test_related_lookup(self):
        device = TrustedDevice.objects.create(
            user=self.ana, token_hash="x" * 64, expires_at="2999-01-01T00:00Z"
        )
        assert TrustedDevice.objects.get(user__email="ANA@example.com") == device

    def test_other_lookups_fail_loudly(self):
        for lookup in ("icontains", "startswith", "gt"):
            with pytest.raises(FieldError):
                list(self.users.filter(**{f"email__{lookup}": "ana"}))
        with pytest.raises(FieldError):
            list(self.users.filter(email=F("first_name")))
        with pytest.raises(FieldError):
            list(self.users.filter(first_name="Ana"))

    def test_empty_and_null_comparisons(self):
        assert set(self.users.filter(first_name="")) == {self.bia}
        assert self.users.filter(birth_date__isnull=True).count() == 2

    def test_is_clear_finds_legacy_values(self):
        table = get_user_model()._meta.db_table
        with connection.cursor() as cursor:
            cursor.execute(
                f"UPDATE {table} SET last_name = 'Clear' WHERE id = %s", [self.bia.pk]
            )
        assert list(self.users.filter(last_name__is_clear=True)) == [self.bia]
        assert self.users.get(pk=self.bia.pk).last_name == "Clear"

    def test_lazy_queryset_uses_the_schema_it_runs_in(self):
        lazy = self.users.filter(email="ana@example.com")
        connection.set_schema_to_public()
        try:
            get_user_model().objects.create_user(
                "ANA@example.com", "pw-123456789", first_name="Platform"
            )
            assert lazy.get().first_name == "Platform"
        finally:
            connection.set_tenant(self.tenant)
        assert lazy.get().first_name == "Ana"
