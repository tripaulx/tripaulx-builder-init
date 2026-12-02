"""Cookie mode keeps the trusted-browser token away from scripts."""

from typing import Any

from django.core import mail
from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient

from tests.accounts.helpers import code_from_mail
from tripaulx.central.models import CentralDevice

from .helpers import APP, CODE, EMAIL, START, CentralTestCase

DEVICE_COOKIE = "tpsdk_central_device"
FORGET_DEVICE = "/api/central/devices/forget/"
ON = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme", "CENTRAL_SESSION_COOKIE": True}


class DeviceCookieTests(CentralTestCase):
    def _trusted(self):
        ticket = self.central("post", START, {"email": EMAIL}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail(), "trust_device": True}
        response = self.central("post", CODE, body)
        mail.outbox = []
        return response

    def _with_device(self, value: str, path: str, data: Any, **headers: str):
        client = APIClient(HTTP_HOST=APP)
        client.cookies[DEVICE_COOKIE] = value
        response = client.post(path, data, format="json", **headers)
        connection.set_tenant(self.tenant)
        return response

    def test_the_token_goes_in_its_own_cookie_never_in_the_body(self):
        with override_settings(TRIPAULX=ON):
            response = self._trusted()
        assert "device_token" not in response.data
        cookie = response.cookies[DEVICE_COOKIE]
        assert cookie.value and cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == "/api/central/"
        assert int(cookie["max-age"]) == 30 * 24 * 3600

    def test_the_cookie_skips_the_code(self):
        with override_settings(TRIPAULX=ON):
            value = self._trusted().cookies[DEVICE_COOKIE].value
            response = self._with_device(value, START, {"email": EMAIL})
        assert response.data["trusted_device"] is True
        assert "ticket" not in response.data
        assert mail.outbox == []

    def test_the_cookie_from_another_origin_is_ignored(self):
        with override_settings(TRIPAULX=ON):
            value = self._trusted().cookies[DEVICE_COOKIE].value
            response = self._with_device(
                value, START, {"email": EMAIL}, HTTP_ORIGIN="https://evil.example"
            )
        assert "ticket" in response.data

    def test_forget_stops_trusting_and_clears_the_cookie(self):
        with override_settings(TRIPAULX=ON):
            value = self._trusted().cookies[DEVICE_COOKIE].value
            out = self._with_device(value, FORGET_DEVICE, {})
            assert out.status_code == 204
            assert out.cookies[DEVICE_COOKIE].value == ""
            assert not CentralDevice.objects.exists()
            response = self._with_device(value, START, {"email": EMAIL})
        assert "ticket" in response.data

    def test_without_cookie_mode_the_body_keeps_the_token(self):
        response = self._trusted()
        assert response.data["device_token"]
        assert DEVICE_COOKIE not in response.cookies
