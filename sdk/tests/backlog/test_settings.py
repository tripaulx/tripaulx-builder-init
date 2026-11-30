"""The settings screen: who reads it and what the general update may change."""

from __future__ import annotations

from tripaulx.backlog.models import BacklogSettings

from .helpers import SETTINGS, BacklogTestCase


class SettingsTests(BacklogTestCase):
    def test_only_admins_read_and_change(self):
        self.assertEqual(self.reporter_api.get(SETTINGS).status_code, 403)
        self.assertEqual(self.reporter_api.patch(SETTINGS, {}).status_code, 403)

        response = self.admin_api.patch(
            SETTINGS,
            {"reporters": [self.other.id], "notified_users": [self.admin.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reporters"], [self.other.id])
        self.assertEqual(self.send(self.reporter).status_code, 403)
        self.assertEqual(self.send(self.other, screenshot=False).status_code, 201)

    def test_screen_lists_users_and_reauth_methods(self):
        response = self.admin_api.get(SETTINGS)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reauth"], {"password": True, "passkey": False})
        self.assertEqual(response.data["trusted_domains"], [])
        self.assertEqual(response.data["notice_emails"], [])
        users = {user["email"]: user for user in response.data["users"]}
        self.assertEqual(len(users), 3)
        self.assertEqual(users["reporter@example.com"]["name"], "Ana Souza")
        self.assertTrue(users["admin@example.com"]["is_admin"])
        self.assertFalse(users["reporter@example.com"]["is_admin"])
        self.assertEqual(users["other@example.com"]["name"], "other@example.com")

    def test_general_update_never_touches_the_domains(self):
        # The PATCH must not become a shortcut around the password.
        response = self.admin_api.patch(
            SETTINGS, {"trusted_domains": ["example.org"]}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(BacklogSettings.load().trusted_domains, [])

    def test_inactive_users_cannot_be_chosen(self):
        self.other.is_active = False
        self.other.save()
        response = self.admin_api.patch(
            SETTINGS, {"reporters": [self.other.id]}, format="json"
        )
        self.assertEqual(response.status_code, 400)
