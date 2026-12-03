"""The native account views: login, second factor, registration, sessions.

Each one is its web view behind :class:`~.base.NativeMixin`; the answers
carry :class:`~..serializers.native.NativeSessionResponse` where the web ones
carry a session. Passkeys, invitations and signup are not native yet (they
need associated domains and universal links).
"""

from __future__ import annotations

from .. import views
from ..serializers.native import (
    NativeLoginResponse,
    NativePasswordChangedResponse,
    NativeRegistrationResponse,
    NativeSessionResponse,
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
NativeSessionListView = native(views.SessionListView)
NativeSessionDetailView = native(views.SessionDetailView)
NativeSessionRevokeOthersView = native(views.SessionRevokeOthersView)

__all__ = [
    "NativeEmailResendView",
    "NativeEmailVerifyView",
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
