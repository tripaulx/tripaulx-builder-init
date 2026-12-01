"""A partner member at the central login: one password opens every client."""

from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD, code_from_mail
from tripaulx.partners.models import Partner

from .helpers import OWNER, PartnerTestCase

APP = "sdk.test"


class PartnerCentralTests(PartnerTestCase):
    def _central(self, method: str, path: str, data=None, session: str = ""):
        client = APIClient(HTTP_HOST=APP)
        if session:
            client.credentials(HTTP_X_CENTRAL_SESSION=session)
        response = getattr(client, method)(f"/api/central/{path}", data, format="json")
        connection.set_tenant(self.tenant)
        return response

    def _session(self) -> str:
        ticket = self._central("post", "start/", {"email": OWNER}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail()}
        return str(self._central("post", "code/", body).data["session"])

    def _states(self, session: str) -> dict:
        data = self._central("get", "workspaces/", session=session).data
        return {item["name"]: item["unlocked"] for item in data["workspaces"]}

    def test_the_client_is_listed_and_opens_with_the_partner_password(self):
        client = self.client_workspace()
        session = self._session()
        assert self._states(session) == {"Acme Co": False, self.tenant.name: False}
        body = {"workspace": str(self.tenant.public_id), "password": PASSWORD}
        assert self._central("post", "password/", body, session).status_code == 200
        assert self._states(session) == {"Acme Co": True, self.tenant.name: True}
        issued = self._central(
            "post", "enter/", {"workspace": str(client.workspace.public_id)}, session
        )
        assert issued.status_code == 200, issued.data

    def test_a_client_created_after_the_password_needs_no_password(self):
        session = self._session()
        body = {"workspace": str(self.tenant.public_id), "password": PASSWORD}
        self._central("post", "password/", body, session)
        client = self.client_workspace()
        issued = self._central(
            "post", "enter/", {"workspace": str(client.workspace.public_id)}, session
        )
        assert issued.status_code == 200, issued.data

    def test_a_revoked_seat_leaves_the_list(self):
        from tripaulx.partners.models import PartnerSeat
        from tripaulx.partners.services import seats

        client = self.client_workspace()
        ana = self.member("ana@example.com", role="owner")
        seats.grant(client, ana, role="owner", actor=self.owner)
        seats.revoke(PartnerSeat.objects.get(email=OWNER), actor=ana)
        assert self._states(self._session()) == {self.tenant.name: False}


class MakePartnerCommandTests(PartnerTestCase):
    def test_command_switches_a_workspace_on_and_off(self):
        Partner.objects.all().delete()
        schema = self.tenant.schema_name
        call_command("make_partner", "--schema", schema, verbosity=0)
        connection.set_tenant(self.tenant)
        assert Partner.objects.get(workspace=self.tenant).is_active
        call_command("make_partner", "--schema", schema, "--off", verbosity=0)
        connection.set_tenant(self.tenant)
        assert not Partner.objects.get(workspace=self.tenant).is_active
