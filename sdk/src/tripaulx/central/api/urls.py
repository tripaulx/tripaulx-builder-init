"""Central login endpoints, for the URLconf of the public schema.

Mount under ``api/central/``::

    path("api/central/", include("tripaulx.central.api.urls"))
"""

from django.urls import path

from . import views

app_name = "central"

urlpatterns = [
    path("start/", views.StartView.as_view(), name="start"),
    path("code/", views.CodeView.as_view(), name="code"),
    path("workspaces/", views.WorkspacesView.as_view(), name="workspaces"),
    path("password/", views.PasswordView.as_view(), name="password"),
    path(
        "passkey/options/",
        views.PasskeyOptionsView.as_view(),
        name="passkey-options",
    ),
    path(
        "passkey/verify/",
        views.PasskeyVerifyView.as_view(),
        name="passkey-verify",
    ),
    path(
        "invitations/accept/",
        views.InvitationAcceptView.as_view(),
        name="invitation-accept",
    ),
    path("enter/", views.EntryPassView.as_view(), name="enter"),
    path("forget/", views.ForgetView.as_view(), name="forget"),
    path("devices/forget/", views.ForgetDeviceView.as_view(), name="forget-device"),
    path("staff/workspaces/", views.StaffWorkspacesView.as_view(), name="staff"),
    path("staff/enter/", views.StaffEnterView.as_view(), name="staff-enter"),
]
