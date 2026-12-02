"""Platform staff create a partner: workspace, partner row, owner invitation."""

from unittest import mock

from django.core import mail
from django_tenants.utils import schema_context, schema_exists

from tripaulx.accounts.models import Invitation
from tripaulx.partners.models import Partner
from tripaulx.tenants.models import Workspace, WorkspaceEvent

from .platform_helpers import OWNER, STAFF, PlatformTestCase

SLUG = "acme_accounting"


class CreatePartnerTests(PlatformTestCase):
    def test_creating_a_partner(self):
        resp = self.create()
        assert resp.status_code == 201, resp.data
        workspace = Workspace.objects.get(schema_name=SLUG)
        assert resp.data["id"] == str(workspace.public_id)
        assert resp.data["name"] == "Acme Accounting"
        assert resp.data["url"] == "http://acme-accounting.sdk.test"
        assert resp.data["owner_invited"] is True and resp.data["active"] is True
        assert resp.data["owners"] == [{"email": OWNER, "accepted": False}]
        assert Partner.objects.get(workspace=workspace).is_active

    def test_the_owner_is_invited_as_owner(self):
        self.create()
        with schema_context(SLUG):
            invitation = Invitation.objects.get()
        assert (invitation.email, invitation.role) == (OWNER, "owner")
        assert invitation.is_pending and invitation.invited_by is None
        assert invitation.full_name == "Ana Souza"
        assert len(mail.outbox) == 1 and mail.outbox[0].to == [OWNER]
        body = mail.outbox[0].body
        assert "http://acme-accounting.sdk.test/accept-invitation?token=" in body
        assert STAFF in body and "Acme Accounting" in body

    def test_the_creation_is_in_the_audit_trail(self):
        self.create()
        event = WorkspaceEvent.objects.get(
            workspace_schema=SLUG, action="partner.created"
        )
        assert (event.actor_email, event.actor_schema) == (STAFF, "public")
        assert event.detail == {"owner": OWNER}

    def test_a_chosen_slug(self):
        resp = self.create(slug="acme_books")
        assert resp.status_code == 201, resp.data
        assert Partner.objects.filter(workspace__schema_name="acme_books").exists()


class CreatePartnerRefusalTests(PlatformTestCase):
    def test_a_slug_that_is_taken(self):
        resp = self.create(slug=self.tenant.schema_name)
        assert resp.status_code == 400
        assert (resp.data["code"], resp.data["field"]) == ("slug_taken", "slug")

    def test_an_invalid_slug(self):
        resp = self.create(slug="9-Not valid")
        assert resp.status_code == 400 and resp.data["code"] == "invalid_slug"

    def test_a_reserved_slug(self):
        resp = self.create(slug="admin")
        assert resp.status_code == 400 and resp.data["code"] == "reserved_slug"

    def test_the_same_name_twice_gets_a_numbered_address(self):
        self.create()
        assert self.create(owner_email="bia@example.com").status_code == 201
        assert Workspace.objects.filter(schema_name=f"{SLUG}_2").exists()

    def test_owner_fields_are_required(self):
        assert self.create(owner_email="not-an-e-mail").status_code == 400
        assert self.create(owner_name="").status_code == 400
        assert not Workspace.objects.filter(schema_name=SLUG).exists()

    def test_nothing_is_left_when_a_step_fails_after_the_schema(self):
        failing = mock.patch.object(
            Partner.objects, "create", side_effect=RuntimeError("boom")
        )
        with failing, self.assertRaises(RuntimeError):
            self.create()
        assert not Workspace.objects.filter(schema_name=SLUG).exists()
        assert not schema_exists(SLUG)
        assert not Partner.objects.exists() and mail.outbox == []


class CreatePartnerServiceTests(PlatformTestCase):
    def test_the_service_leaves_nothing_when_the_invitation_fails(self):
        from tripaulx.partners.services import platform

        boom = RuntimeError("after the schema")
        with (
            mock.patch.object(platform, "invite_owner", side_effect=boom),
            schema_context("public"),
            self.assertRaises(RuntimeError),
        ):
            platform.create_partner(
                name="Acme Accounting",
                owner_email=OWNER,
                owner_name="Ana Souza",
                actor="cli",
            )
        assert not schema_exists(SLUG)
        assert not Workspace.objects.filter(schema_name=SLUG).exists()
