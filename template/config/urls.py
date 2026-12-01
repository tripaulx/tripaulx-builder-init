"""URLconf of workspace (tenant) schemas."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path(f"{settings.ADMIN_URL_PREFIX}/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("api/auth/", include("tripaulx.accounts.api.urls")),
    # Redeems the entry pass of the central login (api/auth/enter/).
    path("api/auth/", include("tripaulx.central.api.urls_workspace")),
    path("api/workspace/", include("tripaulx.accounts.api.urls_workspace")),
    # Legal: governance documents (restricted) and terms/privacy (public).
    path("api/v1/legal/", include("tripaulx.legal.api.urls")),
    path("api/legal/public/", include("tripaulx.legal.api.urls_public")),
    path("api/v1/ai/", include("tripaulx.ai.api.urls")),
    # Backlog of requests sent from the screens (crop, describe, follow).
    path("api/v1/backlog/", include("tripaulx.backlog.api.urls")),
    # Partner workspaces: create clients and seat members (404 elsewhere).
    path("api/partner/", include("tripaulx.partners.api.urls")),
    path("", include("tripaulx.core.urls")),
]

# Development only: OpenAPI docs (always admin-only) and the backlog playground.
if settings.DEBUG:
    urlpatterns += [
        # Playground of the backlog web components (404 unless DEBUG). In
        # production the /backlog route belongs to the project's front end.
        path("backlog/", include("tripaulx.backlog.urls")),
        path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url_name="api-schema"),
            name="api-docs",
        ),
    ]
