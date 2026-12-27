"""Tenant URLconf of the SDK test project."""

from django.contrib import admin
from django.urls import include, path

from tests.project.sample.pages import about
from tests.project.sample.views import whoami
from tripaulx.core.spa import spa_urlpatterns
from tripaulx.site.urls import site_urlpatterns

urlpatterns = [
    *site_urlpatterns(),
    path("admin/", admin.site.urls),
    path("api/auth/", include("tripaulx.accounts.api.urls")),
    path("api/auth/", include("tripaulx.central.api.urls_workspace")),
    path("api/workspace/", include("tripaulx.accounts.api.urls_workspace")),
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path(
        "api/native/v1/auth/",
        include("tripaulx.central.api.urls_native_workspace"),
    ),
    path("api/v1/legal/", include("tripaulx.legal.api.urls")),
    path("api/legal/public/", include("tripaulx.legal.api.urls_public")),
    path("api/v1/ai/", include("tripaulx.ai.api.urls")),
    path("api/v1/backlog/", include("tripaulx.backlog.api.urls")),
    path("api/v1/notifications/", include("tripaulx.notifications.api.urls")),
    path(
        "api/native/v1/notifications/",
        include("tripaulx.notifications.api.urls_native"),
    ),
    path("api/partner/", include("tripaulx.partners.api.urls")),
    path("backlog/", include("tripaulx.backlog.urls")),
    path("whoami/", whoami, name="whoami"),
    path("about/", about, name="about"),
    path("", include("tripaulx.core.urls")),
]

# The built front end (404 while TRIPAULX['SPA_INDEX'] is empty).
urlpatterns += spa_urlpatterns()
