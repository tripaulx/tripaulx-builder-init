"""Shared helpers of the routing tests."""

from __future__ import annotations

from typing import Any

from django.test import Client, override_settings
from django_tenants.utils import schema_context

from tripaulx.core.testing import TenantTestCase
from tripaulx.tenants.models import Workspace
from tripaulx.tenants.services import bootstrap

#: Hostname of the public schema in these tests.
APP = "sdk.test"


def routed(mode: str, **extra: Any) -> override_settings:
    """Override the routing mode for a block or a test."""
    options = {"BASE_DOMAIN": APP, "APP_NAME": "Acme", "WORKSPACE_ROUTING": mode}
    return override_settings(TRIPAULX={**options, **extra})


class RoutingTestCase(TenantTestCase):
    """Test workspace plus clients for the public host and its own host."""

    def app_client(self) -> Client:
        """Return a client that talks to the public hostname."""
        return Client(HTTP_HOST=APP)

    def root(self) -> str:
        """Return the path of the test workspace, e.g. ``/w/<id>/``."""
        return f"/w/{self.tenant.public_id}/"

    def public_workspace(self) -> Workspace:
        """Create the public workspace row and point the public host at it."""
        with schema_context("public"):
            public, _created = bootstrap.ensure_public()
            bootstrap.ensure_domain(APP, public, primary=False)
        return public
