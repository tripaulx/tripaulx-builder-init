"""A partner creates client workspaces and only ever sees its own."""

from django_tenants.utils import schema_context

from tripaulx.central.models import EmailProof
from tripaulx.partners.models import Partner, PartnerClient
from tripaulx.tenants.models import Workspace, WorkspaceEvent

from .helpers import CLIENTS, OWNER, PartnerTestCase, seats_url


class ClientCreationTests(PartnerTestCase):
    def _create(self, name: str = "Acme Co", user=None):
        client = self.api_client(user or self.owner)
        return client.post(CLIENTS, {"name": name}, format="json")

    def test_creating_a_client_workspace(self):
        resp = self._create()
        assert resp.status_code == 201, resp.data
        workspace = Workspace.objects.get(schema_name="acme_co")
        assert resp.data["id"] == str(workspace.public_id)
        assert resp.data["name"] == "Acme Co" and resp.data["seats"] == 1
        link = PartnerClient.objects.get(workspace=workspace)
        assert (link.partner, link.created_by_email) == (self.partner, OWNER)

    def test_the_creator_gets_the_owner_seat_with_the_same_password_record(self):
        self._create()
        client = PartnerClient.objects.get()
        account = self.account_in(client, OWNER)
        assert account.role == "owner" and account.is_active and account.email_verified
        assert account.password == self.owner.password
        proof = EmailProof.objects.get(workspace_schema="acme_co")
        assert (proof.via, proof.user_id) == ("partner_seat", str(account.pk))

    def test_everything_is_in_the_audit_trail(self):
        self._create()
        actions = set(
            WorkspaceEvent.objects.filter(workspace_schema="acme_co").values_list(
                "action", "actor_email", "actor_schema"
            )
        )
        here = self.tenant.schema_name
        assert ("partner.client_created", OWNER, here) in actions
        assert ("partner.seat_granted", OWNER, here) in actions
        assert "workspace.created" in {action for action, _e, _s in actions}

    def test_same_name_twice_gets_a_numbered_address(self):
        self._create()
        assert self._create().status_code == 201
        schemas = set(
            PartnerClient.objects.values_list("workspace__schema_name", flat=True)
        )
        assert schemas == {"acme_co", "acme_co_2"}

    def test_creator_without_a_proven_e_mail_creates_nothing(self):
        admin = self.member("admin@example.com", proven=False, role="admin")
        resp = self._create(user=admin)
        assert resp.status_code == 400
        assert not Workspace.objects.filter(schema_name="acme_co").exists()

    def test_name_is_required(self):
        assert self._create(name=" ").status_code == 400


class PartnerScopeTests(PartnerTestCase):
    def test_plain_members_are_refused(self):
        member = self.member("member@example.com")
        assert self.api_client(member).get(CLIENTS).status_code == 403

    def test_anonymous_is_refused(self):
        assert self.anon_api_client().get(CLIENTS).status_code in (401, 404)

    def test_a_workspace_that_is_not_a_partner_has_no_endpoints(self):
        Partner.objects.all().delete()
        client = self.api_client(self.owner)
        assert client.get(CLIENTS).status_code == 404
        assert (
            client.post(CLIENTS, {"name": "Acme Co"}, format="json").status_code == 404
        )

    def test_a_partner_switched_off_has_no_endpoints(self):
        Partner.objects.update(is_active=False)
        assert self.api_client(self.owner).get(CLIENTS).status_code == 404

    def test_only_the_partners_own_clients_are_listed_or_reached(self):
        mine = self.client_workspace("Acme Co")
        with schema_context("public"):
            other_ws = Workspace(schema_name="other_office", name="Other Office")
            foreign_ws = Workspace(schema_name="foreign_co", name="Foreign Co")
            for workspace in (other_ws, foreign_ws):
                workspace.auto_create_schema = False
                workspace.save()
            other = Partner.objects.create(workspace=other_ws)
            foreign = PartnerClient.objects.create(partner=other, workspace=foreign_ws)
        client = self.api_client(self.owner)
        listed = [item["id"] for item in client.get(CLIENTS).data["workspaces"]]
        assert listed == [str(mine.workspace.public_id)]
        assert client.get(seats_url(foreign)).status_code == 404
        body = {"member": str(self.owner.pk), "role": "admin"}
        assert client.post(seats_url(foreign), body, format="json").status_code == 404
