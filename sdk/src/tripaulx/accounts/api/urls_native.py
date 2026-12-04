"""Native account routes, mounted under ``api/native/v1/auth/``.

On the workspace URLconf, and on the public one for platform staff::

    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),

Every route answers 404 while ``NATIVE_API_ENABLED`` is off. The current
user and every other bearer API stay where they are (``/api/auth/me/``,
``/api/v1/...``): an access token works on any bearer route.
"""

from django.urls import path

from .native import attest
from .native import auth as views

app_name = "tpsdk_accounts_native"

urlpatterns = [
    path("login/", views.NativeLoginView.as_view(), name="login"),
    path("login/verify/", views.NativeLoginVerifyView.as_view(), name="login-verify"),
    path("login/resend/", views.NativeLoginResendView.as_view(), name="login-resend"),
    path("email/verify/", views.NativeEmailVerifyView.as_view(), name="email-verify"),
    path("email/resend/", views.NativeEmailResendView.as_view(), name="email-resend"),
    path("register/", views.NativeRegisterView.as_view(), name="register"),
    path(
        "attest/challenge/",
        attest.NativeAttestChallengeView.as_view(),
        name="attest-challenge",
    ),
    path("attest/key/", attest.NativeAttestKeyView.as_view(), name="attest-key"),
    path(
        "password/reset/",
        views.NativePasswordResetRequestView.as_view(),
        name="password-reset",
    ),
    path(
        "password/reset/confirm/",
        views.NativePasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "passkey/register/begin/",
        views.NativePasskeyRegisterBeginView.as_view(),
        name="passkey-register-begin",
    ),
    path(
        "passkey/register/complete/",
        views.NativePasskeyRegisterCompleteView.as_view(),
        name="passkey-register-complete",
    ),
    path(
        "passkey/login/begin/",
        views.NativePasskeyLoginBeginView.as_view(),
        name="passkey-login-begin",
    ),
    path(
        "passkey/login/complete/",
        views.NativePasskeyLoginCompleteView.as_view(),
        name="passkey-login-complete",
    ),
    path(
        "invitations/accept/",
        views.NativeInvitationAcceptView.as_view(),
        name="invitation-accept",
    ),
    path(
        "password/change/",
        views.NativePasswordChangeView.as_view(),
        name="password-change",
    ),
    path(
        "token/refresh/",
        views.NativeTokenRefreshView.as_view(),
        name="token-refresh",
    ),
    path("logout/", views.NativeLogoutView.as_view(), name="logout"),
    path("sessions/", views.NativeSessionListView.as_view(), name="session-list"),
    path(
        "sessions/revoke-others/",
        views.NativeSessionRevokeOthersView.as_view(),
        name="session-revoke-others",
    ),
    path(
        "sessions/<uuid:pk>/",
        views.NativeSessionDetailView.as_view(),
        name="session-detail",
    ),
]
