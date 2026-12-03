"""The invitation link opens the workspace in every routing mode."""

from django.core import mail
from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.test import APIClient

from tests.tenants.helpers import APP, routed
from tripaulx.accounts.models import Role
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.tenants.services import bootstrap

from .helpers import AccountsTestCase

INVITATIONS = "api/workspace/invitations/"


class InvitationLinkRoutingTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.verified_user("admin@example.com", role=Role.ADMIN)
        self.root = f"/w/{self.tenant.public_id}/"

    def _invite_by_path(self):
        client = APIClient(HTTP_HOST=APP)
        token = refresh_for(self.admin).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        body = {"email": "new@example.com", "role": "member"}
        response = client.post(f"{self.root}{INVITATIONS}", body, format="json")
        connection.set_tenant(self.tenant)
        return response

    def test_path_mode_link_keeps_the_workspace_path(self):
        with routed("path"):
            response = self._invite_by_path()
        assert response.status_code == 201, response.data
        link = f"http://{APP}{self.root.rstrip('/')}/accept-invitation?token="
        assert link in mail.outbox[-1].body

    def test_both_mode_by_path_keeps_the_workspace_path(self):
        self.tenant.domains.all().delete()
        with schema_context("public"):
            public, _created = bootstrap.ensure_public()
            bootstrap.ensure_domain(APP, public, primary=False)
        with routed("both"):
            response = self._invite_by_path()
        assert response.status_code == 201, response.data
        assert f"{self.root.rstrip('/')}/accept-invitation?token=" in (
            mail.outbox[-1].body
        )

    def test_subdomain_mode_link_is_the_request_host(self):
        client = self.api_client(self.admin)
        body = {"email": "new@example.com", "role": "member"}
        assert client.post(f"/{INVITATIONS}", body, format="json").status_code == 201
        domain = self.tenant.get_primary_domain().domain
        assert f"http://{domain}/accept-invitation?token=" in mail.outbox[-1].body
