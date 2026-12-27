"""URLconf of workspace (tenant) schemas."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.decorators.csp import csp_override
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView
from tripaulx.core.spa import spa_urlpatterns
from tripaulx.settings.csp import swagger_ui_policy
from tripaulx.site.urls import site_urlpatterns

# Swagger UI loads from its CDN: only this page allows it (docs/frontend.md).
api_docs = csp_override(swagger_ui_policy())(
    SpectacularSwaggerSplitView.as_view(url_name="api-schema")
)

urlpatterns = [
    # robots.txt, sitemap.xml, llms.txt and llms-full.txt (tripaulx.site).
    *site_urlpatterns(),
    path(f"{settings.ADMIN_URL_PREFIX}/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("api/auth/", include("tripaulx.accounts.api.urls")),
    # Redeems the entry pass of the central login (api/auth/enter/).
    path("api/auth/", include("tripaulx.central.api.urls_workspace")),
    path("api/workspace/", include("tripaulx.accounts.api.urls_workspace")),
    # Native iOS/Android apps: same flows, no cookies, tokens in the body
    # (404 unless APP_NATIVE_API=1). The pass redemption is native/v1/auth/enter/.
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path(
        "api/native/v1/auth/",
        include("tripaulx.central.api.urls_native_workspace"),
    ),
    # Legal: governance documents (restricted) and terms/privacy (public).
    path("api/v1/legal/", include("tripaulx.legal.api.urls")),
    path("api/legal/public/", include("tripaulx.legal.api.urls_public")),
    path("api/v1/ai/", include("tripaulx.ai.api.urls")),
    # Backlog of requests sent from the screens (crop, describe, follow).
    path("api/v1/backlog/", include("tripaulx.backlog.api.urls")),
    # Notification center: in-app list, badge and preferences; the native route
    # registers the push token of an app.
    path("api/v1/notifications/", include("tripaulx.notifications.api.urls")),
    path(
        "api/native/v1/notifications/",
        include("tripaulx.notifications.api.urls_native"),
    ),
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
            api_docs,
            name="api-docs",
        ),
    ]

# The built front end, last: every other path of the workspace answers its
# index.html (APP_SPA_INDEX; empty answers 404 as if the route did not exist).
urlpatterns += spa_urlpatterns()
