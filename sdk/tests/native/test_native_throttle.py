"""The per-installation bucket of the native routes."""

from django.core.cache import cache
from django.utils import timezone

from tripaulx.vault.pii.index import index

from .helpers import INSTALL, LOGOUT, OTHER_INSTALL, NativeTestCase


class InstallationThrottleTests(NativeTestCase):
    def test_a_full_bucket_stops_that_installation_only(self):
        key = index(INSTALL, "installation")[:32]
        now = timezone.now().timestamp()
        cache.set(f"throttle_native_installation_{key}", [now] * 60, 60)
        full = self.app().post(LOGOUT, {}, format="json")
        assert full.status_code == 429 and full.data["code"] == "throttled"
        other = self.app(OTHER_INSTALL).post(LOGOUT, {}, format="json")
        assert other.status_code == 204

    def test_the_bucket_is_keyed_by_the_blind_index(self):
        self.app().post(LOGOUT, {}, format="json")
        key = index(INSTALL, "installation")[:32]
        assert cache.get(f"throttle_native_installation_{key}")
