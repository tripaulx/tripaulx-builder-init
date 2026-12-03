"""On the public schema an installation survives a global pepper rotation."""

from django.conf import settings
from django.test import RequestFactory, override_settings
from django_tenants.utils import schema_context

from tripaulx.accounts.services.sessions import native_client
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import peppers

from .helpers import INSTALL, app_headers

OLD, NEW = peppers.generate_pepper(), peppers.generate_pepper()


def _tripaulx(**extra):
    return override_settings(TRIPAULX={**settings.TRIPAULX, **extra})


def _client():
    return native_client(RequestFactory().get("/", **app_headers(INSTALL)))


class PepperRotationTests(TenantTestCase):
    def test_an_installation_indexed_before_a_rotation_is_still_its_own(self):
        with schema_context("public"):
            with _tripaulx(PII_INDEX_PEPPER=OLD):
                stored = _client().installation
            with _tripaulx(PII_INDEX_PEPPER=NEW, PII_PREVIOUS_INDEX_PEPPERS=(OLD,)):
                client = _client()
                assert client.installation != stored
                assert client.owns(stored) and stored in client.installations()
            with _tripaulx(PII_INDEX_PEPPER=NEW):
                assert not _client().owns(stored)

    def test_a_web_client_owns_only_the_empty_installation(self):
        from tripaulx.accounts.services.sessions.client import ClientInfo

        assert ClientInfo().owns("") and not ClientInfo().owns("abc")
        assert ClientInfo().installations() == [""]
