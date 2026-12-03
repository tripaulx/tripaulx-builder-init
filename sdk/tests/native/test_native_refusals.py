"""Native routes refuse browsers, need an installation id and can be off."""

from .helpers import BASE, LOGIN, REFRESH, NativeTestCase, app_headers

BROWSER = (
    {"HTTP_ORIGIN": "https://app.example.com"},
    {"HTTP_ORIGIN": "null"},
    {"HTTP_SEC_FETCH_SITE": "same-origin"},
    {"HTTP_SEC_FETCH_MODE": "cors"},
    {"HTTP_SEC_FETCH_DEST": "empty"},
    {"HTTP_SEC_FETCH_USER": "?1"},
)


class RefusalTests(NativeTestCase):
    def _post(self, path=LOGIN, **headers):
        client = self.anon_api_client()
        body = {"email": self.user.email, "password": "x"}
        return client.post(path, body, format="json", **headers)

    def test_any_browser_header_is_refused(self):
        for extra in BROWSER:
            resp = self._post(**app_headers(), **extra)
            assert resp.status_code == 403, extra
            assert resp.data["code"] == "browser_not_allowed"
            assert not resp.cookies

    def test_installation_id_is_required_and_must_be_a_uuid(self):
        for value in ("", "not-a-uuid", "00000000-0000-0000-0000-000000000000"):
            headers = app_headers(HTTP_X_INSTALLATION_ID=value)
            resp = self._post(REFRESH, **headers)
            assert resp.status_code == 400, value
            assert resp.data["code"] == "installation_id_required"

    def test_the_browser_check_comes_first(self):
        resp = self._post(HTTP_ORIGIN="https://evil.example")
        assert resp.data["code"] == "browser_not_allowed"

    def test_the_native_api_is_off_by_default(self):
        with self.settings(TRIPAULX=BASE):
            resp = self._post(**app_headers())
        assert resp.status_code == 404 and resp.data["code"] == "not_found"

    def test_an_unknown_platform_is_recorded_as_unknown(self):
        from django.test import RequestFactory

        from tripaulx.accounts.services.sessions import native_client

        headers = app_headers(HTTP_X_CLIENT_PLATFORM="symbian")
        request = RequestFactory().post("/", **headers)
        assert native_client(request).client_kind == "unknown"
