"""Shared helpers of the central login tests."""

from __future__ import annotations

from typing import Any

from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.response import Response
from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD, code_from_mail
from tripaulx.central.services import proofs
from tripaulx.core.testing import TenantAPITestCase
from tripaulx.tenants.services import bootstrap

#: Hostname of the public schema, where the central login answers.
APP = "sdk.test"
EMAIL = "jane@example.com"
START = "/api/central/start/"
CODE = "/api/central/code/"
WORKSPACES = "/api/central/workspaces/"
PASSWORD_URL = "/api/central/password/"
ENTER = "/api/central/enter/"
FORGET = "/api/central/forget/"
REDEEM = "/api/auth/enter/"


class CentralTestCase(TenantAPITestCase):
    """A workspace with one proven member, plus a client for the public host."""

    def setUp(self) -> None:
        """Point the public host at the public schema and create the member."""
        super().setUp()
        with schema_context("public"):
            public, _created = bootstrap.ensure_public()
            bootstrap.ensure_domain(APP, public, primary=False)
        self.user = self.make_user(email=EMAIL, password=PASSWORD)
        proofs.record(self.user, "test")
        self.workspace_id = str(self.tenant.public_id)

    def central(
        self, method: str, path: str, data: Any = None, session: str = ""
    ) -> Response:
        """Call the central login, then go back to the workspace schema."""
        client = APIClient(HTTP_HOST=APP)
        if session:
            client.credentials(HTTP_X_CENTRAL_SESSION=session)
        response = getattr(client, method)(path, data, format="json")
        connection.set_tenant(self.tenant)
        return response

    def prove(self, email: str = EMAIL) -> dict[str, Any]:
        """Run the e-mail and code steps; return the body of the code step."""
        ticket = self.central("post", START, {"email": email}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail()}
        response = self.central("post", CODE, body)
        assert response.status_code == 200, response.data
        return dict(response.data)

    def unlock(self, session: str, password: str = PASSWORD) -> Response:
        """Type the password of the test workspace."""
        body = {"workspace": self.workspace_id, "password": password}
        return self.central("post", PASSWORD_URL, body, session)

    def entry_pass(self, session: str) -> Response:
        """Ask for the pass of the test workspace."""
        return self.central("post", ENTER, {"workspace": self.workspace_id}, session)

    def signed_in(self) -> str:
        """Return a central session with the test workspace unlocked."""
        session = self.prove()["session"]
        assert self.unlock(session).status_code == 200
        return str(session)

    def redeem(self, raw: str, **headers: str) -> Response:
        """Hand a pass to the workspace."""
        client = self.anon_api_client()
        return client.post(REDEEM, {"entry_pass": raw}, format="json", **headers)
