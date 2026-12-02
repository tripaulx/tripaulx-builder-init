"""Helpers of the passkey tests of the central login.

WebAuthn itself is mocked at the py_webauthn call, so the lookup of the
credential, the challenge, the RP ID and the origins all run for real.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest import mock

from django.db import connection
from django.test import override_settings
from rest_framework.response import Response
from rest_framework.test import APIClient

from tests.accounts.helpers import make_passkey

from .helpers import APP, ENTER, REDEEM, WORKSPACES, CentralTestCase

OPTIONS = "/api/central/passkey/options/"
VERIFY = "/api/central/passkey/verify/"
WEBAUTHN = (
    "tripaulx.accounts.services.passkeys.assertions.verify_authentication_response"
)
#: Credential ids are base64url, as browsers send them.
CRED = "Y3JlZC1h"
OTHER_CRED = "Y3JlZC1i"
_BASE = {"BASE_DOMAIN": APP, "APP_NAME": "Acme"}
#: Subdomain mode: the passkeys of every workspace are made for the parent.
SUBDOMAIN = {**_BASE, "WEBAUTHN_RP_ID": APP}
#: Path mode: one hostname, so one RP ID, with nothing to configure.
PATH = {**_BASE, "WORKSPACE_ROUTING": "path"}


class PasskeyTestCase(CentralTestCase):
    """The proven member also holds a passkey; ``tripaulx`` sets the mode."""

    tripaulx: dict[str, Any] = SUBDOMAIN

    def setUp(self) -> None:
        """Apply the routing mode and give the member a passkey."""
        super().setUp()
        override = override_settings(TRIPAULX=self.tripaulx)
        override.enable()
        self.addCleanup(override.disable)
        self.key = make_passkey(self.user, CRED)

    def options(self, session: str, workspace: str = "") -> Response:
        """Ask for the options of a workspace (the test one by default)."""
        body = {"workspace": workspace or self.workspace_id}
        return self.central("post", OPTIONS, body, session)

    def verify(
        self, session: str, cred: str = CRED, workspace: str = "", ok: bool = True
    ) -> tuple[Response, mock.MagicMock]:
        """Post an assertion; the WebAuthn check passes or fails as told."""
        body = {
            "workspace": workspace or self.workspace_id,
            "credential": {"id": cred, "rawId": cred, "type": "public-key"},
        }
        outcome: dict[str, Any] = (
            {"return_value": SimpleNamespace(new_sign_count=1)}
            if ok
            else {"side_effect": ValueError("bad signature")}
        )
        with mock.patch(WEBAUTHN, **outcome) as checked:
            response = self.central("post", VERIFY, body, session)
        return response, checked

    def passkey_unlock(self, session: str, ok: bool = True) -> Response:
        """Run both passkey calls for the test workspace."""
        assert self.options(session).status_code == 200
        return self.verify(session, ok=ok)[0]

    def unlocked(self, session: str) -> bool:
        """Whether the test workspace is unlocked in ``session``."""
        data = self.central("get", WORKSPACES, session=session).data
        return bool(data["workspaces"][0]["unlocked"])

    def enter_with(self, session: str) -> Response:
        """Ask for a pass and redeem it where the routing mode says."""
        body = {"workspace": self.workspace_id}
        issued = self.central("post", ENTER, body, session)
        assert issued.status_code == 200, issued.data
        return self.redeem_here(issued.data["entry_pass"])

    def redeem_here(self, raw: str) -> Response:
        """Redeem a pass on the workspace address of the active mode."""
        if self.tripaulx.get("WORKSPACE_ROUTING") != "path":
            return self.redeem(raw)
        client = APIClient(HTTP_HOST=APP)
        path = f"/w/{self.workspace_id}{REDEEM}"
        response = client.post(path, {"entry_pass": raw}, format="json")
        connection.set_tenant(self.tenant)
        return response
