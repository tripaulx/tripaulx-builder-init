"""The native account views: login, second factor, registration, sessions.

Each one is its web view behind :class:`~.base.NativeMixin`; the answers
carry :class:`~..serializers.native.NativeSessionResponse` where the web ones
carry a session. Passkeys need the apps in ``MOBILE_APPS`` (their origins);
an invitation link and the signup page reach the app as universal links.
"""

from __future__ import annotations

from .. import views
from ..serializers.native import (
    NativeLoginResponse,
    NativePasswordChangedResponse,
    NativeRegistrationResponse,
    NativeSessionResponse,
    NativeSignupResponse,
)
from .views import NativeLogoutView, NativeTokenRefreshView, native

NativeLoginView = native(views.LoginView, {200: NativeLoginResponse})
NativeLoginVerifyView = native(views.LoginVerifyView, {200: NativeSessionResponse})
NativeLoginResendView = native(views.LoginResendView)
NativeEmailVerifyView = native(views.EmailVerifyView, {200: NativeSessionResponse})
NativeEmailResendView = native(views.EmailResendView)
NativeRegisterView = native(views.RegisterView, {201: NativeRegistrationResponse})
NativePasswordChangeView = native(
    views.PasswordChangeView, {200: NativePasswordChangedResponse}
)
NativePasswordResetRequestView = native(views.PasswordResetRequestView)
NativePasswordResetConfirmView = native(views.PasswordResetConfirmView)
NativePasskeyRegisterBeginView = native(views.PasskeyRegisterBeginView)
NativePasskeyRegisterCompleteView = native(views.PasskeyRegisterCompleteView)
NativePasskeyLoginBeginView = native(views.PasskeyLoginBeginView)
NativePasskeyLoginCompleteView = native(
    views.PasskeyLoginCompleteView, {200: NativeLoginResponse}
)
NativeInvitationAcceptView = native(
    views.InvitationAcceptView, {201: NativeSessionResponse}
)
#: Public schema only (``urls_native_public``): lives on the app host.
NativeSignupView = native(
    views.SignupView, {201: NativeSignupResponse}, tag="native-public"
)
NativeSessionListView = native(views.SessionListView)
NativeSessionDetailView = native(views.SessionDetailView)
NativeSessionRevokeOthersView = native(views.SessionRevokeOthersView)

__all__ = [
    "NativeEmailResendView",
    "NativeEmailVerifyView",
    "NativeInvitationAcceptView",
    "NativePasskeyLoginBeginView",
    "NativePasskeyLoginCompleteView",
    "NativePasskeyRegisterBeginView",
    "NativePasskeyRegisterCompleteView",
    "NativePasswordResetConfirmView",
    "NativePasswordResetRequestView",
    "NativeSignupView",
    "NativeLoginResendView",
    "NativeLoginVerifyView",
    "NativeLoginView",
    "NativeLogoutView",
    "NativePasswordChangeView",
    "NativeRegisterView",
    "NativeSessionDetailView",
    "NativeSessionListView",
    "NativeSessionRevokeOthersView",
    "NativeTokenRefreshView",
]
