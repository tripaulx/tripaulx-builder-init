"""Shared helpers of the partner tests."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import connection
from django_tenants.utils import schema_context

from tests.accounts.helpers import PASSWORD
from tripaulx.central.services import proofs
from tripaulx.core.testing import TenantAPITestCase
from tripaulx.partners.models import Partner, PartnerClient
from tripaulx.partners.services import clients
from tripaulx.tenants.services import bootstrap

CLIENTS = "/api/partner/workspaces/"
OWNER = "owner@example.com"


def seats_url(client: PartnerClient, seat: Any = None) -> str:
    """Return the seats URL of a client (or of one seat)."""
    base = f"{CLIENTS}{client.workspace.public_id}/seats/"
    return base if seat is None else f"{base}{seat}/"


class PartnerTestCase(TenantAPITestCase):
    """The test workspace is a partner, with one proven owner."""

    def setUp(self) -> None:
        """Make the workspace a partner and create its owner."""
        super().setUp()
        with schema_context("public"):
            public, _created = bootstrap.ensure_public()
            bootstrap.ensure_domain("sdk.test", public, primary=False)
        self.partner = Partner.objects.create(workspace=self.tenant)
        self.owner = self.member(OWNER, role="owner")

    def member(self, email: str, proven: bool = True, **extra: Any) -> Any:
        """Create a member of the partner, with a proven e-mail by default."""
        user = self.make_user(email=email, password=PASSWORD, **extra)
        if proven:
            proofs.record(user, "test")
        return user

    def client_workspace(self, name: str = "Acme Co") -> PartnerClient:
        """Create a client workspace owned by the partner's owner."""
        client = clients.create(self.partner, self.owner, name)
        connection.set_tenant(self.tenant)
        return client

    def account_in(self, client: PartnerClient, email: str) -> Any:
        """Return the account of ``email`` inside the client schema."""
        with schema_context(client.workspace.schema_name):
            return get_user_model().objects.filter(email__iexact=email).first()
