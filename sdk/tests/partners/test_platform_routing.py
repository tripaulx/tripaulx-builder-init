"""The address of a new partner in each routing mode, and the CLI."""

from io import StringIO

from django.core import mail
from django.core.management import CommandError, call_command
from django.db import connection
from django_tenants.utils import schema_context
import pytest

from tests.tenants.helpers import routed
from tripaulx.partners.models import Partner
from tripaulx.tenants.models import Domain, Workspace, WorkspaceEvent

from .platform_helpers import OWNER, PlatformTestCase, partner_url


class PartnerRoutingTests(PlatformTestCase):
    def test_path_mode_gives_the_path_address_and_link(self):
        with routed("path"):
            created = self.create().data
            workspace = Workspace.objects.get(public_id=created["id"])
            root = f"http://sdk.test/w/{workspace.public_id}"
            assert created["url"] == root
            assert f"{root}/accept-invitation?token=" in mail.outbox[0].body
            assert not Domain.objects.filter(tenant=workspace).exists()
            accepted = self.accept(created["url"], self.token())
        assert accepted.status_code == 201, accepted.data

    def test_subdomain_mode_creates_the_domain(self):
        created = self.create().data
        workspace = Workspace.objects.get(public_id=created["id"])
        domain = Domain.objects.get(tenant=workspace)
        assert domain.domain == "acme-accounting.sdk.test" and domain.is_primary


class CreatePartnerCommandTests(PlatformTestCase):
    def _run(self, *extra: str) -> str:
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command(
                "create_partner",
                "--name",
                "Acme Accounting",
                "--owner-email",
                OWNER,
                "--owner-name",
                "Ana Souza",
                *extra,
                stdout=out,
            )
        connection.set_tenant(self.tenant)
        return out.getvalue()

    def test_the_command_creates_and_invites(self):
        assert "acme_accounting" in self._run()
        assert Partner.objects.filter(workspace__schema_name="acme_accounting").exists()
        assert mail.outbox[0].to == [OWNER]
        assert "https://acme-accounting.sdk.test/accept-invitation" in (
            mail.outbox[0].body
        )
        event = WorkspaceEvent.objects.get(action="partner.created")
        assert (event.actor_email, event.actor_schema) == ("cli", "public")

    def test_the_command_records_the_operator(self):
        self._run("--slug", "acme_books", "--actor", "ops@example.com")
        event = WorkspaceEvent.objects.get(action="partner.created")
        assert (event.workspace_schema, event.actor_email) == (
            "acme_books",
            "ops@example.com",
        )

    def test_the_command_explains_a_refusal(self):
        with pytest.raises(CommandError, match="slug_taken"):
            self._run("--slug", self.tenant.schema_name)
        connection.set_tenant(self.tenant)


class MadeByCommandTests(PlatformTestCase):
    def test_a_partner_without_an_invitation_has_nothing_to_resend(self):
        with schema_context("public"):
            Partner.objects.create(workspace=self.tenant)
        resp = self.as_public(
            "post", partner_url(self.workspace_id, "resend-invitation/")
        )
        assert resp.status_code == 404 and resp.data["code"] == "invitation_not_found"
        self.make_user(email="boss@example.com", role="owner")
        resp = self.as_public(
            "post", partner_url(self.workspace_id, "resend-invitation/")
        )
        assert resp.status_code == 400 and resp.data["code"] == "owner_joined"
        listed = self.as_public("get", "/api/platform/partners/").data["partners"]
        assert listed[0]["owners"] == [{"email": "boss@example.com", "accepted": True}]
