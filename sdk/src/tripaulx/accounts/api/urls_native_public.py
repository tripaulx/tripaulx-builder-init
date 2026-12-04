"""Native public-schema routes, mounted under ``api/native/v1/auth/``.

Mount it next to :mod:`.urls_native` in the public URLconf::

    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native_public")),
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),

Every route answers 404 while ``NATIVE_API_ENABLED`` is off.
"""

from django.urls import path

from .native import auth as views

app_name = "tpsdk_accounts_native_public"

urlpatterns = [
    path("signup/", views.NativeSignupView.as_view(), name="signup"),
]
