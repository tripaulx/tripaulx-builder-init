import re

from django.core import mail
from django.test import override_settings
from tripaulx.core.testing import TenantAPITestCase

PASSWORD = "correct-horse-battery-42"
APP = {"HTTP_X_INSTALLATION_ID": "6f1c2a7e-3b4d-4c5e-9f60-718293a4b5c6"}


class NativeRouteTests(TenantAPITestCase):
    def test_native_routes_are_mounted_and_off_by_default(self):
        client = self.anon_api_client()
        resp = client.post("/api/native/v1/auth/login/", {}, format="json", **APP)
        assert resp.status_code == 404
        assert client.get("/api/auth/config/").data["native_api_enabled"] is False

    def test_an_app_signs_in_without_cookies(self):
        self.make_user(email="jane@example.com", password=PASSWORD, email_verified=True)
        client = self.anon_api_client()
        client.credentials(**APP)
        body = {"email": "jane@example.com", "password": PASSWORD}
        with override_settings(TRIPAULX=_cookie_modes_on()):
            start = client.post("/api/native/v1/auth/login/", body, format="json")
            code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
            step = {"ticket": start.data["ticket"], "code": code}
            done = client.post("/api/native/v1/auth/login/verify/", step, format="json")
        assert done.status_code == 200, done.data
        assert done.data["refresh"] and done.data["access_expires_in"] == 15 * 60
        assert not done.cookies and not start.cookies and not client.cookies

    def test_browsers_are_refused(self):
        headers = {**APP, "HTTP_ORIGIN": "https://example.com"}
        with override_settings(TRIPAULX={**_options(), "NATIVE_API_ENABLED": True}):
            resp = self.anon_api_client().post(
                "/api/native/v1/auth/login/", {}, format="json", **headers
            )
        assert resp.status_code == 403 and resp.data["code"] == "browser_not_allowed"


def _options() -> dict:
    from django.conf import settings

    return dict(settings.TRIPAULX)


def _cookie_modes_on() -> dict:
    """Native routes on, and every browser cookie mode on: still no cookie."""
    cookies = {"REFRESH_COOKIE": True, "CENTRAL_SESSION_COOKIE": True}
    return {**_options(), "NATIVE_API_ENABLED": True, **cookies}
