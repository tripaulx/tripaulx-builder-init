"""The notification center is installed, routed and private to each person."""

from django.conf import settings
from tripaulx.core.testing import TenantAPITestCase
from tripaulx.notifications.models import Notification

API = "/api/v1/notifications/"


def test_notifications_app_is_installed_per_workspace():
    assert "tripaulx.notifications" in settings.TENANT_APPS
    assert "tripaulx.notifications" not in settings.SHARED_APPS
    assert "notifications" in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]


class NotificationRoutesTests(TenantAPITestCase):
    def test_each_person_reads_only_their_own(self):
        member = self.make_user("member@example.com")
        Notification.objects.create(user=member, kind="demo", title="Hello")
        api = self.api_client(member)
        assert api.get(f"{API}unread/").json() == {"count": 1}
        assert api.get(API).json()["results"][0]["title"] == "Hello"
        other = self.api_client(self.make_user("other@example.com"))
        assert other.get(API).json()["results"] == []
        assert self.anon_api_client().get(API).status_code == 401
