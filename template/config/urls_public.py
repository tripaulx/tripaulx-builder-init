"""URLconf of the public schema (apex domain: platform admin, signup)."""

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
    # Signup (creates a workspace) and workspace lookup exist only here.
    path("api/auth/", include("tripaulx.accounts.api.urls_public")),
    path("api/auth/", include("tripaulx.accounts.api.urls")),
    # Central login: one sign-in for people in several workspaces.
    path("api/central/", include("tripaulx.central.api.urls")),
    # Native iOS/Android apps (404 unless APP_NATIVE_API=1): platform staff
    # sign in here, and the central login of the apps.
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native_public")),
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),
    # Platform staff (is_staff of this schema): create and manage partners.
    path("api/platform/partners/", include("tripaulx.partners.api.urls_platform")),
    # Terms of use and privacy policy, also served on the apex domain.
    path("api/legal/public/", include("tripaulx.legal.api.urls_public")),
    # OpenAPI docs, served to platform admins only (SPECTACULAR_SETTINGS).
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        api_docs,
        name="api-docs",
    ),
    # E-mail previews with sample data (404 unless DEBUG).
    path("__mail/", include("tripaulx.mail.urls")),
    path("", include("tripaulx.core.urls")),
    # The built front end, last (APP_SPA_INDEX; empty answers 404).
    *spa_urlpatterns(),
]
