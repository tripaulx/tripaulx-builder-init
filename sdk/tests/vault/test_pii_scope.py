"""Scopes: workspace keys inside a workspace, the platform key in public."""

from django.db import connection
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.models import WorkspaceKey
from tripaulx.vault.pii import crypto, scope
from tripaulx.vault.services import VaultError

HERE = crypto.location("people", "email")


class ScopeTests(TenantTestCase):
    def _public(self):
        connection.set_schema_to_public()
        self.addCleanup(connection.set_tenant, self.tenant)

    def test_auto_resolves_to_the_workspace(self):
        assert scope.resolve() == self.tenant.schema_name
        assert scope.resolve("platform") == scope.PLATFORM

    def test_auto_resolves_to_the_platform_in_public(self):
        self._public()
        assert scope.resolve() == scope.PLATFORM == "@platform"

    def test_unknown_scope_is_refused(self):
        with pytest.raises(ValueError):
            scope.resolve("global")

    def test_public_values_use_the_platform_key(self):
        self._public()
        token = crypto.encrypt("ana@example.com", context=HERE)
        assert token.startswith("tv2.") and "ana" not in token
        assert crypto.decrypt(token, context=HERE) == "ana@example.com"
        assert WorkspaceKey.objects.filter(workspace_schema="@platform").exists()

    def test_a_workspace_value_does_not_decrypt_in_public(self):
        token = crypto.encrypt("ana@example.com", context=HERE)
        self._public()
        with pytest.raises(VaultError):
            crypto.decrypt(token, context=HERE)

    def test_platform_scope_reads_the_same_from_a_workspace(self):
        token = crypto.encrypt("ana@example.com", "platform", context=HERE)
        self._public()
        assert crypto.decrypt(token, context=HERE) == "ana@example.com"

    def test_legacy_clear_values_pass_through(self):
        assert crypto.decrypt("ana@example.com", context=HERE) == "ana@example.com"
        assert crypto.encrypt("", context=HERE) == ""
        assert crypto.decrypt("", context=HERE) == ""
        token = crypto.encrypt("x", context=HERE)
        assert crypto.encrypt(token, context=HERE) != token
