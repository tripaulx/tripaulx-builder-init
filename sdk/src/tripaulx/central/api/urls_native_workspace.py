"""The native pass redemption, for the URLconf of the workspaces.

Mount next to the native accounts API, so the default
``CENTRAL_NATIVE_ENTER_PATH`` (``/api/native/v1/auth/enter/``) reaches it::

    path(
        "api/native/v1/auth/",
        include("tripaulx.central.api.urls_native_workspace"),
    )
"""

from django.urls import path

from .views import native as views

urlpatterns = [
    path("enter/", views.NativeEnterView.as_view(), name="central-native-enter"),
]
