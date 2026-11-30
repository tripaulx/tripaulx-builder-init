"""One person in two workspaces: the list, the pass and the shared password."""

from django.contrib.auth import get_user_model
from django.db import connection
from django_tenants.utils import schema_context
import pytest

from tests.accounts.helpers import PASSWORD
from tripaulx.central.services import proofs
from tripaulx.tenants.services.provisioning import provision_workspace

from .helpers import EMAIL, ENTER, PASSWORD_URL, CentralTestCase

SECOND = "acme_two"


class TwoWorkspaceTests(CentralTestCase):
    def _second(self, password: str = PASSWORD, same_record: bool = False):
        """Create a second workspace with a proven account of the same e-mail."""

        def setup(_workspace):
            user = get_user_model().objects.create_user(email=EMAIL, password=password)
            if same_record:
                get_user_model().objects.filter(pk=user.pk).update(
                    password=self.user.password
                )
            proofs.record(user, "test")
            return user

        with schema_context("public"):
            workspace, _user = provision_workspace("Acme Two", SECOND, setup=setup)
        connection.set_tenant(self.tenant)
        return workspace

    def _states(self, session: str) -> dict:
        data = self.central("get", "/api/central/workspaces/", session=session).data
        return {item["name"]: item["unlocked"] for item in data["workspaces"]}

    def test_both_workspaces_are_listed(self):
        self._second()
        names = [item["name"] for item in self.prove()["workspaces"]]
        assert names == sorted(["Acme Two", self.tenant.name])

    def test_a_different_password_keeps_the_other_workspace_locked(self):
        other = self._second(password="another-strong-password-77")
        session = self.signed_in()
        assert self._states(session) == {"Acme Two": False, self.tenant.name: True}
        body = {"workspace": str(other.public_id)}
        assert self.central("post", ENTER, body, session).status_code == 403

    def test_the_same_password_record_unlocks_both(self):
        self._second(same_record=True)
        session = self.signed_in()
        assert self._states(session) == {"Acme Two": True, self.tenant.name: True}

    def test_the_same_password_typed_twice_is_not_the_same_record(self):
        self._second()
        session = self.signed_in()
        assert self._states(session) == {"Acme Two": False, self.tenant.name: True}

    def test_pass_of_one_workspace_is_refused_by_the_other(self):
        other = self._second(same_record=True)
        session = self.signed_in()
        body = {"workspace": str(other.public_id)}
        raw = self.central("post", ENTER, body, session).data["entry_pass"]
        assert self.redeem(raw).status_code == 401

    def test_unlocking_the_other_workspace_with_its_own_password(self):
        other = self._second(password="another-strong-password-77")
        session = self.signed_in()
        body = {
            "workspace": str(other.public_id),
            "password": "another-strong-password-77",
        }
        assert self.central("post", PASSWORD_URL, body, session).status_code == 200
        assert self._states(session) == {"Acme Two": True, self.tenant.name: True}


pytestmark = pytest.mark.django_db
