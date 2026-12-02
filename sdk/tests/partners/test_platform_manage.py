"""Platform staff list partners, switch them off and resend the invitation."""

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.test import APIClient

from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.partners.models import Partner, PartnerClient
from tripaulx.tenants.models import Workspace, WorkspaceEvent

from .platform_helpers import OWNER, PARTNERS, STAFF, PlatformTestCase, partner_url


class PartnerListTests(PlatformTestCase):
    def test_list_fields(self):
        created = self.create().data
        with schema_context("public"):
            client_ws = Workspace(schema_name="client_co", name="Client Co")
            client_ws.auto_create_schema = False
            client_ws.save()
            partner = Partner.objects.get(workspace__public_id=created["id"])
            PartnerClient.objects.create(partner=partner, workspace=client_ws)
        listed = self.as_public("get", PARTNERS).data["partners"]
        assert listed == [
            {
                "id": created["id"],
                "name": "Acme Accounting",
                "url": "http://acme-accounting.sdk.test",
                "active": True,
                "created_at": listed[0]["created_at"],
                "clients": 1,
                "owners": [{"email": OWNER, "accepted": False}],
            }
        ]

    def test_accepting_lists_the_owner_here_and_at_the_central_login(self):
        created = self.create().data
        accepted = self.accept(created["url"], self.token())
        assert accepted.status_code == 201, accepted.data
        assert accepted.data["user"]["role"] == "owner"
        listed = self.as_public("get", PARTNERS).data["partners"][0]
        assert listed["owners"] == [{"email": OWNER, "accepted": True}]
        with schema_context("acme_accounting"):
            owner = get_user_model().objects.get(email=OWNER)
            assert (owner.first_name, owner.last_name) == ("Ana", "Souza")
        mail.outbox = []
        names = [item["name"] for item in self.prove(OWNER)["workspaces"]]
        assert names == ["Acme Accounting"]


class PartnerSwitchTests(PlatformTestCase):
    def test_switching_off_hides_the_partner_api_in_its_workspace(self):
        created = self.create().data
        self.accept(created["url"], self.token())
        with schema_context("acme_accounting"):
            owner = get_user_model().objects.get(email=OWNER)
            access = str(refresh_for(owner).access_token)
        off = self.as_public("patch", partner_url(created["id"]), {"active": False})
        assert off.status_code == 200 and off.data["active"] is False
        client = APIClient(HTTP_HOST="acme-accounting.sdk.test")
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert client.get("/api/partner/workspaces/").status_code == 404
        connection.set_tenant(self.tenant)
        self.as_public("patch", partner_url(created["id"]), {"active": True})
        assert client.get("/api/partner/workspaces/").status_code == 200
        connection.set_tenant(self.tenant)
        actions = WorkspaceEvent.objects.filter(actor_email=STAFF).values_list(
            "action", flat=True
        )
        assert {"partner.deactivated", "partner.activated"} <= set(actions)

    def test_switching_is_idempotent(self):
        created = self.create().data
        body = {"active": True}
        assert self.as_public("patch", partner_url(created["id"]), body).data["active"]
        assert not WorkspaceEvent.objects.filter(action="partner.activated").exists()


class ResendInvitationTests(PlatformTestCase):
    def test_resending_replaces_the_link(self):
        created = self.create().data
        old = self.token()
        resp = self.as_public("post", partner_url(created["id"], "resend-invitation/"))
        assert resp.status_code == 200, resp.data
        assert resp.data["email"] == OWNER and resp.data["owner_invited"] is True
        assert len(mail.outbox) == 2 and self.token() != old
        assert self.accept(created["url"], old).status_code == 400
        assert self.accept(created["url"], self.token()).status_code == 201
        assert WorkspaceEvent.objects.filter(
            action="partner.invitation_resent", actor_email=STAFF
        ).exists()

    def test_no_resend_once_the_owner_joined(self):
        created = self.create().data
        self.accept(created["url"], self.token())
        resp = self.as_public("post", partner_url(created["id"], "resend-invitation/"))
        assert resp.status_code == 400 and resp.data["code"] == "owner_joined"
