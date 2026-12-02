"""Only platform staff, with the JWT of the public schema, reach the API."""

import uuid

from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.test import APIClient

from tests.central.helpers import APP
from tests.tenants.helpers import routed
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.tenants.models import Workspace

from .platform_helpers import BODY, PARTNERS, PlatformTestCase, partner_url


class PlatformAccessTests(PlatformTestCase):
    def test_a_public_user_who_is_not_staff_is_refused(self):
        assert self.as_public("get", PARTNERS, user=self.plain).status_code == 403
        resp = self.as_public("post", PARTNERS, BODY, user=self.plain)
        assert resp.status_code == 403
        assert not Workspace.objects.filter(schema_name="acme_accounting").exists()

    def test_anonymous_is_refused(self):
        client = APIClient(HTTP_HOST=APP)
        assert client.get(PARTNERS).status_code == 401
        assert client.post(PARTNERS, BODY, format="json").status_code == 401
        connection.set_tenant(self.tenant)

    def test_a_workspace_token_is_refused_on_the_public_schema(self):
        access = str(refresh_for(self.user).access_token)
        client = APIClient(HTTP_HOST=APP)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert client.get(PARTNERS).status_code == 401
        connection.set_tenant(self.tenant)

    def test_staff_who_left_is_refused(self):
        with schema_context("public"):
            type(self.staff).objects.filter(pk=self.staff.pk).update(is_staff=False)
        assert self.as_public("get", PARTNERS).status_code == 403

    def test_unknown_ids_are_404(self):
        missing = uuid.uuid4()
        patch = self.as_public("patch", partner_url(missing), {"active": False})
        resend = self.as_public("post", partner_url(missing, "resend-invitation/"))
        assert (patch.status_code, resend.status_code) == (404, 404)
        assert patch.data["code"] == "not_found"

    def test_a_workspace_that_is_not_a_partner_is_404(self):
        resp = self.as_public("patch", partner_url(self.workspace_id), {"active": True})
        assert resp.status_code == 404

    def test_not_served_inside_a_workspace(self):
        client = self.api_client(self.user)
        assert client.get(PARTNERS).status_code == 404
        with routed("path"):
            inside = APIClient(HTTP_HOST=APP).get(f"/w/{self.workspace_id}{PARTNERS}")
        connection.set_tenant(self.tenant)
        assert inside.status_code == 404
