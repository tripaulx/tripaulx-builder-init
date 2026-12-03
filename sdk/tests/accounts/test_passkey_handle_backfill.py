"""The backfill gives every existing account one handle, and only one."""

from importlib import import_module

from django.apps import apps

from tripaulx.accounts.models import PasskeyHandle

from .helpers import AccountsTestCase

MIGRATION = "tripaulx.accounts.migrations.0006_backfill_passkey_handles"


class PasskeyHandleBackfillTests(AccountsTestCase):
    def test_every_account_gets_one_and_a_second_run_changes_nothing(self):
        users = [self.verified_user(f"user{n}@example.com") for n in range(3)]
        backfill = import_module(MIGRATION).backfill
        backfill(apps, None)
        first = dict(PasskeyHandle.objects.values_list("user_id", "handle"))
        assert set(first) >= {user.pk for user in users}
        assert len(set(first.values())) == len(first)
        backfill(apps, None)
        assert dict(PasskeyHandle.objects.values_list("user_id", "handle")) == first
