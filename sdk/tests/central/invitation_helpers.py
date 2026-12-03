"""Helpers of the informative invitation tests (central login side)."""

from __future__ import annotations

from typing import Any

from django.test import override_settings
from rest_framework.response import Response

from tripaulx.accounts.models import Invitation
from tripaulx.accounts.services import invitations

from .helpers import CentralTestCase

GUEST = "guest@example.com"
NEW_PASSWORD = "a-brand-new-password-77"
ACCEPT = "/api/central/invitations/accept/"
CPF = "529.982.247-25"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
INFORMATIVE = {
    **BASE,
    "INVITATION_MODE": "informative",
    "INVITATION_FIELDS": {
        "required": ("tax_id",),
        "fields": ("display_name", "birth_date"),
    },
}


class InvitationTestCase(CentralTestCase):
    """The central test case in informative mode; the member owns the workspace."""

    tripaulx: dict[str, Any] = INFORMATIVE

    def setUp(self) -> None:
        """Turn informative invitations on; make the member an owner."""
        override = override_settings(TRIPAULX=self.tripaulx)
        override.enable()
        self.addCleanup(override.disable)
        super().setUp()
        self.user.role = "owner"
        self.user.save(update_fields=["role"])

    def invite(
        self, email: str = GUEST, role: str = "admin", full_name: str = "Bia Souza"
    ) -> Invitation:
        """Invite ``email`` to the test workspace, as its owner."""
        return invitations.create(
            self.user,
            email,
            role,
            origin=f"http://{self.tenant.get_primary_domain().domain}",
            workspace=self.tenant.name,
            full_name=full_name,
        )

    def listed(self, session: str) -> list[dict[str, Any]]:
        """Return the invitation entries of the central list."""
        found = self.central("get", "/api/central/workspaces/", session=session)
        assert found.status_code == 200, found.data
        return [item for item in found.data["workspaces"] if "invitation" in item]

    def accept(self, session: str, **override: Any) -> Response:
        """Accept the invitation of the test workspace with valid data."""
        body = {
            "workspace": self.workspace_id,
            "full_name": "Beatriz Souza",
            "password": NEW_PASSWORD,
            "password_confirm": NEW_PASSWORD,
            "tax_id": CPF,
            "display_name": "Bia",
            "birth_date": "1990-05-17",
            **override,
        }
        return self.central("post", ACCEPT, body, session)
