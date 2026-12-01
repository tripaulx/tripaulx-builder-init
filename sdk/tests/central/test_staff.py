"""Platform staff entering a workspace through its support account."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django_tenants.utils import schema_context
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from tests.accounts.helpers import ME, REFRESH
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.central.models import EntryPass
from tripaulx.central.services import support
from tripaulx.tenants.models import WorkspaceEvent

from .helpers import APP, CentralTestCase

SUPPORT = "support@platform.example"
STAFF = "staff@platform.example"
ON = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme", "CENTRAL_SUPPORT_EMAIL": SUPPORT}
LIST = "/api/central/staff/workspaces/"
ASK = "/api/central/staff/enter/"


class StaffTestCase(CentralTestCase):
    def setUp(self):
        super().setUp()
        override = override_settings(TRIPAULX=ON)
        override.enable()
        self.addCleanup(override.disable)
        with schema_context("public"):
            self.staff = get_user_model().objects.create_user(
                email=STAFF, password="x", is_staff=True
            )
            self.plain = get_user_model().objects.create_user(email="p@x.example")
        self.account, _created = support.ensure_account(self.tenant.schema_name)
        connection.set_tenant(self.tenant)

    def as_public(self, user, method: str, path: str, data=None):
        with schema_context("public"):
            access = str(refresh_for(user).access_token)
        client = APIClient(HTTP_HOST=APP)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        response = getattr(client, method)(path, data, format="json")
        connection.set_tenant(self.tenant)
        return response

    def ask(self, user=None):
        body = {"workspace": self.workspace_id}
        return self.as_public(user or self.staff, "post", ASK, body)


class StaffEntryTests(StaffTestCase):
    def test_staff_lists_every_workspace(self):
        data = self.as_public(self.staff, "get", LIST).data["workspaces"]
        assert {
            "id": self.workspace_id,
            "name": self.tenant.name,
            "can_enter": True,
        } in data

    def test_staff_enters_with_one_access_token_and_no_refresh(self):
        issued = self.ask()
        assert issued.status_code == 200, issued.data
        resp = self.redeem(issued.data["entry_pass"])
        assert resp.status_code == 200, resp.data
        assert "refresh" not in resp.data and resp.data["staff_actor"] == STAFF
        token = AccessToken(resp.data["access"])
        assert (
            token["staff_actor"] == STAFF and token["schema"] == self.tenant.schema_name
        )
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        assert client.get(ME).data["email"] == SUPPORT

    def test_asking_and_entering_are_in_the_trail(self):
        self.redeem(self.ask().data["entry_pass"])
        trail = WorkspaceEvent.objects.filter(workspace_schema=self.tenant.schema_name)
        actions = {(e.action, e.actor_email) for e in trail}
        assert ("staff.entry_requested", STAFF) in actions
        assert ("staff.entry", STAFF) in actions

    def test_the_session_cannot_be_renewed(self):
        resp = self.redeem(self.ask().data["entry_pass"])
        body = {"refresh": resp.data["access"]}
        assert (
            self.anon_api_client().post(REFRESH, body, format="json").status_code == 401
        )


class StaffRefusalTests(StaffTestCase):
    def test_only_staff_may_ask(self):
        assert self.ask(self.plain).status_code == 403
        assert self.as_public(self.plain, "get", LIST).status_code == 403

    def test_anonymous_may_not_ask(self):
        resp = APIClient(HTTP_HOST=APP).post(ASK, {"workspace": self.workspace_id})
        connection.set_tenant(self.tenant)
        assert resp.status_code == 401

    def test_a_workspace_token_does_not_open_the_staff_endpoints(self):
        access = str(refresh_for(self.user).access_token)
        client = APIClient(HTTP_HOST=APP)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        resp = client.post(ASK, {"workspace": self.workspace_id}, format="json")
        connection.set_tenant(self.tenant)
        assert resp.status_code == 401

    def test_the_workspace_closes_the_door(self):
        type(self.account).objects.filter(pk=self.account.pk).update(is_active=False)
        assert self.ask().status_code == 400
        listed = self.as_public(self.staff, "get", LIST).data["workspaces"]
        assert {
            "id": self.workspace_id,
            "name": self.tenant.name,
            "can_enter": False,
        } in listed

    def test_closing_the_door_after_the_pass_was_issued(self):
        raw = self.ask().data["entry_pass"]
        type(self.account).objects.filter(pk=self.account.pk).update(is_active=False)
        assert self.redeem(raw).status_code == 401

    def test_staff_who_left_cannot_use_a_pass(self):
        raw = self.ask().data["entry_pass"]
        with schema_context("public"):
            get_user_model().objects.filter(pk=self.staff.pk).update(is_staff=False)
        assert self.redeem(raw).status_code == 401

    def test_a_member_pass_cannot_be_turned_into_a_staff_pass(self):
        session = self.signed_in()
        raw = self.entry_pass(session).data["entry_pass"]
        EntryPass.objects.update(actor_email=STAFF)
        resp = self.redeem(raw)
        assert resp.status_code == 200 and "refresh" in resp.data
        assert resp.data["user"]["email"] == self.user.email

    def test_switched_off_without_a_support_e_mail(self):
        with override_settings(
            TRIPAULX={"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
        ):
            assert self.ask().status_code == 404

    def test_an_existing_support_account_is_never_reactivated(self):
        type(self.account).objects.filter(pk=self.account.pk).update(is_active=False)
        account, created = support.ensure_account(self.tenant.schema_name)
        connection.set_tenant(self.tenant)
        assert not created and not account.is_active
