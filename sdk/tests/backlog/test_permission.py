"""Who may send requests and what ``permission/`` reports."""

from __future__ import annotations

from tripaulx.backlog.models import BacklogItem

from .helpers import API, ITEMS, BacklogTestCase


class PermissionTests(BacklogTestCase):
    def test_permission_follows_the_settings(self):
        response = self.reporter_api.get(f"{API}permission/")
        self.assertEqual(
            response.data, {"can_report": True, "is_admin": False, "new_count": 0}
        )
        response = self.api_client(self.other).get(f"{API}permission/")
        self.assertFalse(response.data["can_report"])

        self.send(self.reporter)
        response = self.admin_api.get(f"{API}permission/")
        self.assertEqual(
            response.data, {"can_report": True, "is_admin": True, "new_count": 1}
        )

    def test_member_outside_the_list_gets_403(self):
        response = self.send(self.other)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(BacklogItem.objects.exists())
        self.assertEqual(self.bucket, {})

    def test_anonymous_gets_401(self):
        self.assertEqual(self.anon_api_client().get(ITEMS).status_code, 401)
        self.assertEqual(
            self.anon_api_client().get(f"{API}permission/").status_code, 401
        )
