"""The oldest app version still served (``NATIVE_MIN_VERSIONS``)."""

import pytest

from tripaulx.accounts.services.sessions import versions

from .helpers import COOKIES, LOGIN, NativeTestCase


@pytest.mark.parametrize(
    ("raw", "parsed"),
    [
        ("2.10.1", (2, 10, 1)),
        ("v3", (3,)),
        ("2.4.0 (311)", (2, 4, 0)),
        ("beta", None),
        ("", None),
    ],
)
def test_versions_compare_by_their_leading_numbers(raw, parsed):
    assert versions.parse(raw) == parsed


class NativeMinimumVersionTests(NativeTestCase):
    tripaulx = {**COOKIES, "NATIVE_MIN_VERSIONS": {"ios": "1.10", "android": ""}}

    def post(self, **headers):
        body = {"email": self.user.email, "password": "x"}
        return self.app(**headers).post(LOGIN, body, format="json")

    def test_an_older_app_is_told_to_update(self):
        resp = self.post()  # the test app is 1.4.0
        assert resp.status_code == 426
        assert resp.data["code"] == "client_update_required"
        assert resp.data["min_version"] == "1.10"

    def test_an_app_without_a_version_is_refused_too(self):
        assert self.post(HTTP_X_CLIENT_VERSION="").status_code == 426

    def test_the_minimum_and_newer_pass(self):
        for version in ("1.10", "1.10.0", "1.12", "2"):
            resp = self.post(HTTP_X_CLIENT_VERSION=version)
            assert resp.status_code != 426, version

    def test_a_platform_without_a_minimum_is_not_refused(self):
        resp = self.post(HTTP_X_CLIENT_PLATFORM="android")
        assert resp.status_code != 426
