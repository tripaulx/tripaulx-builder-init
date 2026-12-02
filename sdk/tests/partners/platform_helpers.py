"""Shared helpers of the platform (staff) partner tests."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.response import Response
from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD
from tests.central.helpers import APP, CentralTestCase
from tripaulx.accounts.services.tokens import refresh_for

PARTNERS = "/api/platform/partners/"
STAFF = "staff@platform.example"
OWNER = "ana@example.com"
BODY = {"name": "Acme Accounting", "owner_email": OWNER, "owner_name": "Ana Souza"}
TOKEN_RE = re.compile(r"token=([\w-]+)")


def partner_url(public_id: Any, tail: str = "") -> str:
    """Return the URL of one partner (plus ``tail``, e.g. ``resend-invitation/``)."""
    return f"{PARTNERS}{public_id}/{tail}"


class PlatformTestCase(CentralTestCase):
    """The public host, one platform staff member and one plain public user."""

    def setUp(self) -> None:
        """Create the staff member and a public user who is not staff."""
        super().setUp()
        with schema_context("public"):
            users = get_user_model().objects
            self.staff = users.create_user(email=STAFF, password="x", is_staff=True)
            self.plain = users.create_user(email="plain@platform.example")
        connection.set_tenant(self.tenant)

    def as_public(
        self, method: str, path: str, data: Any = None, user: Any = None
    ) -> Response:
        """Call the public schema with the JWT of ``user`` (staff by default)."""
        with schema_context("public"):
            access = str(refresh_for(user or self.staff).access_token)
        client = APIClient(HTTP_HOST=APP)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        with self.captureOnCommitCallbacks(execute=True):
            response = getattr(client, method)(path, data, format="json")
        connection.set_tenant(self.tenant)
        return response

    def create(self, **changes: Any) -> Response:
        """Create a partner through the API."""
        return self.as_public("post", PARTNERS, {**BODY, **changes})

    def token(self, index: int = -1) -> str:
        """Return the invitation token of a sent e-mail (the last by default)."""
        match = TOKEN_RE.search(mail.outbox[index].body)
        assert match is not None, "the e-mail should carry the invitation link"
        return match.group(1)

    def accept(self, url: str, token: str) -> Response:
        """Accept the invitation on the new workspace's own address."""
        parts = urlsplit(url)
        client = APIClient(HTTP_HOST=parts.netloc)
        body = {"token": token, "password": PASSWORD, "password_confirm": PASSWORD}
        response = client.post(
            f"{parts.path}/api/auth/invitations/accept/", body, format="json"
        )
        connection.set_tenant(self.tenant)
        return response
