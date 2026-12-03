"""A staff pass asked in cookie mode is bound to the staff member's browser."""

from django.test import override_settings

from .test_staff import ON, StaffTestCase

BIND = "tpsdk_pass_bind"


class StaffPassBindingTests(StaffTestCase):
    def test_only_the_browser_that_asked_redeems_it(self):
        with override_settings(TRIPAULX={**ON, "REFRESH_COOKIE": True}):
            issued = self.ask()
            assert issued.status_code == 200, issued.data
            assert issued.cookies[BIND]["httponly"]
            raw = issued.data["entry_pass"]
            assert self.redeem(raw).status_code == 401
            again = self.ask()
            client = self.anon_api_client()
            client.cookies[BIND] = again.cookies[BIND].value
            redeemed = client.post(
                "/api/auth/enter/", {"entry_pass": again.data["entry_pass"]}
            )
        assert redeemed.status_code == 200, redeemed.data
