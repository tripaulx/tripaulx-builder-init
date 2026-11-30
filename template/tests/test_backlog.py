from django.conf import settings
from django.test import override_settings
from tripaulx.accounts.models import Role
from tripaulx.core.testing import TenantAPITestCase


def test_backlog_app_is_installed_per_workspace():
    assert "tripaulx.backlog" in settings.TENANT_APPS
    assert "tripaulx.backlog" not in settings.SHARED_APPS
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    assert {"backlog_submit", "backlog_reauth"} <= set(rates)


class BacklogRoutesTests(TenantAPITestCase):
    def test_member_cannot_report_until_listed_and_admin_can(self):
        member = self.api_client()
        response = member.get("/api/v1/backlog/permission/")
        assert response.status_code == 200
        assert response.data == {"can_report": False, "is_admin": False, "new_count": 0}

        owner = self.make_user(email="owner@example.com", role=Role.OWNER)
        response = self.api_client(owner).post(
            "/api/v1/backlog/items/",
            {"kind": "question", "description": "Where do I change this?"},
            format="multipart",
        )
        assert response.status_code == 201, response.data
        assert response.data["number"] == 1
        assert (
            self.api_client(owner).get("/api/v1/backlog/settings/").status_code == 200
        )
        assert member.get("/api/v1/backlog/settings/").status_code == 403

    def test_playground_is_hidden_without_debug(self):
        assert self.tenant_client().get("/backlog/").status_code == 404

    @override_settings(DEBUG=True)
    def test_static_entry_of_the_components_is_found(self):
        from django.contrib.staticfiles import finders

        assert finders.find("tripaulx/backlog/backlog.js")
        assert finders.find("tripaulx/backlog/vendor/modern-screenshot.mjs")
