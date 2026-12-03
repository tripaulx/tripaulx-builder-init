"""Users are found by e-mail through the blind index everywhere."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
import pytest

from tripaulx.accounts.models import Role
from tripaulx.accounts.services import admins, members

from .helpers import AccountsTestCase


class UserLookupTests(AccountsTestCase):
    def test_by_email(self):
        user = self.make_user("Ana@Example.com")
        users = get_user_model().objects
        assert users.by_email("ana@example.COM").get() == user
        assert users.get_by_natural_key("ANA@example.com") == user
        assert not users.by_email("").exists() and not users.by_email(None).exists()

    def test_members_are_sorted_in_memory_ignoring_case(self):
        for email in ("carla@example.com", "Bia@example.com", "ana@example.com"):
            self.make_user(email)
        assert [u.email for u in members.members()] == [
            "ana@example.com",
            "Bia@example.com",
            "carla@example.com",
        ]

    def test_admin_creation_refuses_an_existing_e_mail_in_any_case(self):
        self.make_user("ana@example.com")
        with pytest.raises(admins.AdminError) as exc:
            admins.check_identity(connection.schema_name, "ANA@example.com", "Ana")
        assert exc.value.extra["field"] == "email"

    def test_recovery_codes_command_finds_the_user_by_e_mail(self):
        self.make_user("ana@example.com", role=Role.OWNER)
        out = StringIO()
        call_command(
            "generate_recovery_codes",
            "--schema",
            connection.schema_name,
            "--user",
            "ANA@Example.com",
            "--quantity",
            "2",
            stdout=out,
        )
        connection.set_tenant(self.tenant)
        assert "2 recovery codes" in out.getvalue()
