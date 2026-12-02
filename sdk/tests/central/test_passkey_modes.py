"""Which RP ID each routing mode uses, and passkeys across two workspaces."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django_tenants.utils import schema_context

from tests.accounts.helpers import make_passkey
from tripaulx.central.services import proofs
from tripaulx.tenants.models import Domain
from tripaulx.tenants.services.provisioning import provision_workspace

from .helpers import APP, EMAIL, WORKSPACES
from .passkey_helpers import OTHER_CRED, SUBDOMAIN, PasskeyTestCase

UNPINNED = {"BASE_DOMAIN": APP, "APP_NAME": "Acme"}
BOTH = {**UNPINNED, "WORKSPACE_ROUTING": "both"}


class RelyingPartyTests(PasskeyTestCase):
    def _listed(self, session: str) -> bool:
        data = self.central("get", WORKSPACES, session=session).data
        return bool(data["workspaces"][0]["passkey"])

    def test_subdomains_without_a_pinned_rp_id_offer_no_passkey(self):
        session = self.prove()["session"]
        with override_settings(TRIPAULX=UNPINNED):
            assert self._listed(session) is False
            resp = self.options(session)
            assert resp.status_code == 400 and resp.data["passkey_unavailable"]
            assert self.verify(session)[0].status_code == 401

    def test_both_mode_uses_the_domain_of_a_workspace_that_has_one(self):
        session = self.prove()["session"]
        with override_settings(TRIPAULX=BOTH):
            assert self._listed(session) is False
            assert self.options(session).status_code == 400

    def test_both_mode_uses_the_app_host_for_a_workspace_by_path(self):
        Domain.objects.filter(tenant=self.tenant).delete()
        session = self.prove()["session"]
        with override_settings(TRIPAULX=BOTH):
            assert self._listed(session) is True
            resp = self.options(session)
            assert resp.status_code == 200 and resp.data["options"]["rpId"] == APP

    def test_a_pinned_rp_id_must_cover_the_central_host(self):
        session = self.prove()["session"]
        pinned = {**SUBDOMAIN, "WEBAUTHN_RP_ID": "elsewhere.example.com"}
        with override_settings(TRIPAULX=pinned):
            assert self.options(session).status_code == 400


class TwoWorkspacePasskeyTests(PasskeyTestCase):
    def _second(self):
        """Create a second workspace whose account holds the same password record."""

        def setup(_workspace):
            user = get_user_model().objects.create_user(email=EMAIL)
            get_user_model().objects.filter(pk=user.pk).update(
                password=self.user.password
            )
            proofs.record(user, "test")
            make_passkey(user, OTHER_CRED)
            return user

        with schema_context("public"):
            workspace, _user = provision_workspace("Acme Two", "acme_two", setup=setup)
        connection.set_tenant(self.tenant)
        return str(workspace.public_id)

    def _states(self, session: str) -> dict:
        data = self.central("get", WORKSPACES, session=session).data
        return {item["name"]: item["unlocked"] for item in data["workspaces"]}

    def test_a_passkey_unlocks_its_own_workspace_only(self):
        self._second()
        session = self.prove()["session"]
        assert self.passkey_unlock(session).status_code == 200
        assert self._states(session) == {"Acme Two": False, self.tenant.name: True}

    def test_a_challenge_of_one_workspace_fails_in_the_other(self):
        second = self._second()
        session = self.prove()["session"]
        self.options(session)
        resp, checked = self.verify(session, cred=OTHER_CRED, workspace=second)
        assert resp.status_code == 401
        checked.assert_not_called()

    def test_a_credential_of_one_workspace_fails_in_the_other(self):
        second = self._second()
        session = self.prove()["session"]
        self.options(session, second)
        resp, checked = self.verify(session, workspace=second)
        assert resp.status_code == 401
        checked.assert_not_called()

    def test_each_workspace_with_its_own_passkey(self):
        second = self._second()
        session = self.prove()["session"]
        self.options(session, second)
        resp, _checked = self.verify(session, cred=OTHER_CRED, workspace=second)
        assert resp.status_code == 200, resp.data
        assert self._states(session) == {"Acme Two": True, self.tenant.name: False}
