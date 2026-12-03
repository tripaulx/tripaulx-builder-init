"""Helpers of the native central login tests."""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.test import override_settings
from rest_framework.response import Response
from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD, code_from_mail
from tests.central.helpers import APP, CentralTestCase

from .helpers import COOKIES, INSTALL, app_headers

C = "/api/native/v1/central/"


class NativeCentralTestCase(CentralTestCase):
    """The central login test case, talking like the app."""

    def setUp(self) -> None:
        """Turn the native API and every cookie mode on."""
        super().setUp()
        override = override_settings(TRIPAULX=COOKIES)
        override.enable()
        self.addCleanup(override.disable)

    def app_central(
        self,
        method: str,
        step: str,
        data: Any = None,
        session: str = "",
        installation: str = INSTALL,
    ) -> Response:
        """Call a native central step on the app host."""
        client = APIClient(HTTP_HOST=APP)
        headers = app_headers(installation)
        if session:
            headers["HTTP_X_CENTRAL_SESSION"] = session
        client.credentials(**headers)
        response = getattr(client, method)(f"{C}{step}", data, format="json")
        assert not response.cookies, response.cookies
        connection.set_tenant(self.tenant)
        return response

    def app_signed_in(self, installation: str = INSTALL, **code: Any) -> dict:
        """Prove the e-mail and unlock the workspace; return the code body."""
        started = self.app_central(
            "post", "start/", {"email": self.user.email}, installation=installation
        )
        body = {"ticket": started.data["ticket"], "code": code_from_mail(), **code}
        opened = self.app_central("post", "code/", body, installation=installation)
        assert opened.status_code == 200, opened.data
        unlock = {"workspace": self.workspace_id, "password": PASSWORD}
        session = opened.data["session"]
        resp = self.app_central("post", "password/", unlock, session, installation)
        assert resp.status_code == 200, resp.data
        return dict(opened.data)

    def app_pass(self, session: str, installation: str = INSTALL) -> Response:
        """Ask for the pass of the test workspace."""
        data = {"workspace": self.workspace_id}
        return self.app_central("post", "enter/", data, session, installation)
