"""The playground is a DEBUG tool: 404 otherwise, staff session required."""

from __future__ import annotations

from django.test import override_settings

from tripaulx.accounts.models import Role
from tripaulx.core.testing import TenantTestCase

URL = "/backlog/"


class PlaygroundTests(TenantTestCase):
    def test_is_404_without_debug_even_for_staff(self):
        staff = self.make_user("staff@example.com", is_staff=True, role=Role.ADMIN)
        client = self.tenant_client()
        client.force_login(staff)
        self.assertEqual(client.get(URL).status_code, 404)

    @override_settings(DEBUG=True)
    def test_anonymous_goes_to_the_admin_login(self):
        response = self.tenant_client().get(URL)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    @override_settings(DEBUG=True)
    def test_member_without_staff_access_is_refused(self):
        client = self.tenant_client()
        client.force_login(self.make_user("member@example.com"))
        self.assertEqual(client.get(URL).status_code, 302)

    @override_settings(DEBUG=True)
    def test_staff_gets_the_components_and_a_token(self):
        staff = self.make_user("staff@example.com", is_staff=True, role=Role.ADMIN)
        client = self.tenant_client()
        client.force_login(staff)
        response = client.get(URL)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("<tripaulx-backlog-page>", html)
        self.assertIn("<tripaulx-backlog-capture>", html)
        self.assertIn("tripaulx/backlog/backlog.js", html)
        self.assertIn('"/api/v1/backlog/"', html)
        self.assertIn('id="backlog-token"', html)
