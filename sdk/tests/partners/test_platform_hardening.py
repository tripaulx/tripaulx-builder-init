"""Edges of the platform API: who is refused, and what is never touched."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django_tenants.utils import schema_context, schema_exists
from rest_framework.test import APIClient

from tests.central.helpers import APP
from tests.tenants.helpers import routed
from tripaulx.accounts.models import Invitation
from tripaulx.accounts.services import invitations
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.tenants.models import Workspace
from tripaulx.tenants.services.domains import request_origin

from .platform_helpers import PARTNERS, PlatformTestCase, partner_url

ORPHAN = "acme_orphan"


class PlatformGateTests(PlatformTestCase):
    def test_deactivated_staff_is_refused(self):
        with schema_context("public"):
            type(self.staff).objects.filter(pk=self.staff.pk).update(is_active=False)
        assert self.as_public("get", PARTNERS).status_code in (401, 403)

    def test_staff_of_a_workspace_schema_is_refused_on_the_public_one(self):
        insider = self.make_user(email="insider@example.com", is_staff=True)
        client = APIClient(HTTP_HOST=APP)
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh_for(insider).access_token}"
        )
        assert client.get(PARTNERS).status_code == 401
        connection.set_tenant(self.tenant)

    def test_not_served_inside_a_workspace_in_both_mode(self):
        with routed("both"):
            inside = APIClient(HTTP_HOST=APP).get(f"/w/{self.workspace_id}{PARTNERS}")
        connection.set_tenant(self.tenant)
        assert inside.status_code == 404


class ExistingSchemaTests(PlatformTestCase):
    def test_a_schema_that_already_exists_is_never_adopted_nor_dropped(self):
        with connection.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA "{ORPHAN}"')
            cursor.execute(f'CREATE TABLE "{ORPHAN}".keep (id int)')
        resp = self.create(slug=ORPHAN)
        assert resp.status_code == 400 and resp.data["code"] == "slug_taken"
        assert schema_exists(ORPHAN)
        assert not Workspace.objects.filter(schema_name=ORPHAN).exists()
        with connection.cursor() as cursor:
            cursor.execute(f'SELECT count(*) FROM "{ORPHAN}".keep')


class ResendAfterHandoffTests(PlatformTestCase):
    def test_a_pending_owner_invitation_of_the_workspace_is_not_resent(self):
        created = self.create().data
        self.accept(created["url"], self.token())
        with schema_context("acme_accounting"):
            owner = get_user_model().objects.get(role="owner")
            invitations.create(
                owner, "bia@example.com", "owner", origin="x", workspace="Acme"
            )
        resp = self.as_public("post", partner_url(created["id"], "resend-invitation/"))
        assert resp.status_code == 400 and resp.data["code"] == "owner_joined"
        with schema_context("acme_accounting"):
            mine = Invitation.objects.get(email="bia@example.com")
            assert mine.invited_by_id == owner.pk and mine.is_pending


class OriginWithoutRequestTests(PlatformTestCase):
    def test_the_scheme_follows_the_settings(self):
        with override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False):
            assert request_origin(None, "a.example.com") == "https://a.example.com"
        with override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False):
            assert request_origin(None, "a.example.com") == "http://a.example.com"
        with override_settings(DEBUG=True, SECURE_SSL_REDIRECT=True):
            assert request_origin(None, "a.example.com") == "https://a.example.com"
