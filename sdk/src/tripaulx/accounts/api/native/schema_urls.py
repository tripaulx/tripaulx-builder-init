r"""Every native route in one URLconf, to generate the native OpenAPI schema.

For client code generation, not for serving::

    manage.py spectacular --urlconf tripaulx.accounts.api.native.schema_urls \\
        --file native.yml --validate --fail-on-warn

The tag of each operation tells its base URL: ``native-auth`` lives on the
workspace (``<workspace_url>/api/native/v1/auth/``; platform staff use the app
host), ``native-central`` and ``native-public`` on the app host.
"""

from django.urls import include, path

urlpatterns = [
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native_public")),
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path(
        "api/native/v1/auth/",
        include("tripaulx.central.api.urls_native_workspace"),
    ),
    path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),
]
