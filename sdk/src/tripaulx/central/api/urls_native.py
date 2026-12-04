"""Native central login routes, for the URLconf of the public schema.

Mount under ``api/native/v1/central/``::

    path("api/native/v1/central/", include("tripaulx.central.api.urls_native"))

Every route answers 404 while ``NATIVE_API_ENABLED`` (or the central login)
is off.
"""

from django.urls import path

from .views import native as views

app_name = "central_native"

urlpatterns = [
    path("start/", views.NativeStartView.as_view(), name="start"),
    path("code/", views.NativeCodeView.as_view(), name="code"),
    path("workspaces/", views.NativeWorkspacesView.as_view(), name="workspaces"),
    path("password/", views.NativePasswordView.as_view(), name="password"),
    path(
        "passkey/options/",
        views.NativePasskeyOptionsView.as_view(),
        name="passkey-options",
    ),
    path(
        "passkey/verify/",
        views.NativePasskeyVerifyView.as_view(),
        name="passkey-verify",
    ),
    path(
        "invitations/accept/",
        views.NativeInvitationAcceptView.as_view(),
        name="invitation-accept",
    ),
    path("enter/", views.NativeEntryPassView.as_view(), name="enter"),
    path("forget/", views.NativeForgetView.as_view(), name="forget"),
    path(
        "devices/forget/",
        views.NativeForgetDeviceView.as_view(),
        name="forget-device",
    ),
]
