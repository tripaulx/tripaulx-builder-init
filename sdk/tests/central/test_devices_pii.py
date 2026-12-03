"""Trusted browsers keep the index of the e-mail and survive a pepper rotation."""

from django.conf import settings
from django.test import RequestFactory, override_settings
from django_tenants.utils import schema_context

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.central.models import CentralDevice
from tripaulx.central.services import devices
from tripaulx.central.services.emails import email_index
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import peppers

OLD, NEW = peppers.generate_pepper(), peppers.generate_pepper()


def _tripaulx(**extra):
    return override_settings(TRIPAULX={**settings.TRIPAULX, **extra})


class TrustedBrowserTests(TenantTestCase):
    def _trust(self) -> str:
        request = RequestFactory().get(
            "/", REMOTE_ADDR="198.51.100.7", HTTP_USER_AGENT="Browser/9"
        )
        with schema_context("public"):
            return str(devices.trust(request, email_index("ana@example.com")))

    def test_the_row_holds_the_index_and_ciphertexts_only(self):
        raw = self._trust()
        with schema_context("public"):
            device = CentralDevice.objects.get()
            assert device.email == "" and device.issued_ip == "198.51.100.7"
            assert_encrypted(CentralDevice, device.pk, "issued_ip", "user_agent")
            assert_absent(CentralDevice, "ana", "198.51.100.7", "Browser/9")
            assert devices.recognize("ANA@example.com", raw)
            assert not devices.recognize("bob@example.com", raw)

    def test_a_browser_trusted_before_a_rotation_is_still_recognized(self):
        with _tripaulx(PII_INDEX_PEPPER=OLD):
            raw = self._trust()
        with _tripaulx(PII_INDEX_PEPPER=NEW, PII_PREVIOUS_INDEX_PEPPERS=(OLD,)):
            with schema_context("public"):
                assert devices.recognize("ana@example.com", raw)
        with _tripaulx(PII_INDEX_PEPPER=NEW):
            with schema_context("public"):
                assert not devices.recognize("ana@example.com", raw)
