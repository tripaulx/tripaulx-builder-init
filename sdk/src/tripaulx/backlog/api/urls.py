"""Routes of the backlog API; projects mount them at ``api/v1/backlog/``.

The settings are a singleton, hence plain paths; requests are resources with
ids, served by the router.
"""

from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    BacklogItemViewSet,
    DomainsView,
    DomainView,
    NoticeEmailConfirmView,
    NoticeEmailResendView,
    NoticeEmailsView,
    NoticeEmailView,
    PermissionView,
    ReauthPasskeyView,
    SettingsView,
)

app_name = "tpsdk_backlog"

router = DefaultRouter()
router.include_root_view = False
router.register("items", BacklogItemViewSet, basename="item")

urlpatterns = [
    path("permission/", PermissionView.as_view(), name="permission"),
    path("settings/", SettingsView.as_view(), name="settings"),
    path(
        "settings/reauth/passkey/", ReauthPasskeyView.as_view(), name="reauth-passkey"
    ),
    path("settings/domains/", DomainsView.as_view(), name="domains"),
    path("settings/domains/<str:domain>/", DomainView.as_view(), name="domain"),
    path("settings/emails/", NoticeEmailsView.as_view(), name="notice-emails"),
    path("settings/emails/<uuid:pk>/", NoticeEmailView.as_view(), name="notice-email"),
    path(
        "settings/emails/<uuid:pk>/confirm/",
        NoticeEmailConfirmView.as_view(),
        name="notice-email-confirm",
    ),
    path(
        "settings/emails/<uuid:pk>/resend/",
        NoticeEmailResendView.as_view(),
        name="notice-email-resend",
    ),
    *router.urls,
]
