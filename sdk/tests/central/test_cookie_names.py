"""The refresh cookies of the public schema and of a workspace never collide.

In path mode both live on one hostname: the public cookie (path ``/``) is also
sent to every ``/w/<id>/``. With one name, a staff member signed in on the
public schema broke their workspace session.
"""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django_tenants.utils import schema_context
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from tests.accounts.helpers import REFRESH
from tests.tenants.helpers import routed
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.central.checks import cookie_names_distinct

from .helpers import APP, CentralTestCase

WORKSPACE = "tpsdk_refresh"
PUBLIC = "tpsdk_refresh_public"


class CookieNameTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        with schema_context("public"):
            self.staff = get_user_model().objects.create_user(
                email="staff@platform.example", is_staff=True
            )
            self.public_token = str(refresh_for(self.staff))
        self.workspace_token = str(refresh_for(self.user))
        self.root = f"/w/{self.workspace_id}/"

    def _refresh(self, path: str, cookie_header: str):
        with routed("path", REFRESH_COOKIE=True):
            client = APIClient(HTTP_HOST=APP)
            resp = client.post(path, {}, format="json", HTTP_COOKIE=cookie_header)
        connection.set_tenant(self.tenant)
        return resp

    def _schema_of(self, resp) -> str:
        return AccessToken(resp.data["access"])["schema"]

    def test_with_both_cookies_each_endpoint_reads_its_own(self):
        both = f"{WORKSPACE}={self.workspace_token}; {PUBLIC}={self.public_token}"
        inside = self._refresh(f"{self.root}api/auth/token/refresh/", both)
        assert inside.status_code == 200, inside.data
        assert self._schema_of(inside) == self.tenant.schema_name
        assert inside.cookies[WORKSPACE]["path"] == self.root
        public = self._refresh(REFRESH, both)
        assert public.status_code == 200, public.data
        assert self._schema_of(public) == "public"
        assert public.cookies[PUBLIC]["path"] == "/"
        # A browser never sends the /w/<id>/ cookie here; one sent anyway is
        # taken for an old public cookie, expired at "/" only.
        assert public.cookies[WORKSPACE]["path"] == "/"

    def test_an_old_public_cookie_does_not_shadow_the_workspace_one(self):
        # Before the rename the public cookie had the workspace's name; the
        # browser lists the most specific path (the workspace's) first.
        old = f"{WORKSPACE}={self.workspace_token}; {WORKSPACE}={self.public_token}"
        inside = self._refresh(f"{self.root}api/auth/token/refresh/", old)
        assert inside.status_code == 200, inside.data
        assert self._schema_of(inside) == self.tenant.schema_name

    def test_an_old_public_cookie_is_moved_to_the_new_name(self):
        resp = self._refresh(REFRESH, f"{WORKSPACE}={self.public_token}")
        assert resp.status_code == 200, resp.data
        assert resp.cookies[PUBLIC].value and resp.cookies[PUBLIC]["path"] == "/"
        gone = resp.cookies[WORKSPACE]
        assert gone.value == "" and gone["path"] == "/"

    def test_signing_out_of_the_public_schema_clears_its_cookie(self):
        with schema_context("public"):
            access = str(refresh_for(self.staff).access_token)
        with routed("path", REFRESH_COOKIE=True):
            client = APIClient(HTTP_HOST=APP)
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
            out = client.post(
                "/api/auth/logout/", {}, format="json", HTTP_COOKIE=f"{PUBLIC}=x"
            )
        connection.set_tenant(self.tenant)
        assert out.status_code == 204
        assert out.cookies[PUBLIC].value == "" and out.cookies[PUBLIC]["path"] == "/"
        assert WORKSPACE not in out.cookies


class CookieNameCheckTests(CentralTestCase):
    def test_the_default_names_are_distinct(self):
        assert cookie_names_distinct() == []

    def test_a_repeated_name_is_an_error(self):
        options = {"CENTRAL_SESSION_COOKIE_NAME": PUBLIC}
        with override_settings(TRIPAULX=options):
            errors = cookie_names_distinct()
        assert [error.id for error in errors] == ["tripaulx.E001"]
        assert "CENTRAL_SESSION_COOKIE_NAME" in errors[0].msg
