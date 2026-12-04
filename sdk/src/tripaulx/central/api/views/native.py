"""Native central views: the web steps behind ``NativeMixin``.

The central session comes from ``X-Central-Session`` only and stays in the
body; trusted-device tokens too. A pass asked for here is bound to the app
installation and is redeemed at ``CENTRAL_NATIVE_ENTER_PATH``. Unlocking a
workspace with a passkey needs the apps in ``MOBILE_APPS`` (their origins).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiParameter

from tripaulx.accounts.api.native.views import native as native_view
from tripaulx.accounts.api.serializers.native import NativeEnterResponse

from ..serializers.native import (
    NativeCentralOpenedResponse,
    NativeCentralStartResponse,
    NativeDeviceSerializer,
)
from .enter import EnterView
from .invitations import InvitationAcceptView
from .login import CodeView, ForgetDeviceView, StartView
from .passkey import PasskeyOptionsView, PasskeyVerifyView
from .workspaces import EntryPassView, ForgetView, PasswordView, WorkspacesView

SESSION = OpenApiParameter(
    "X-Central-Session",
    str,
    OpenApiParameter.HEADER,
    required=True,
    description="The central session token (`session` of the code step).",
)
TAG = "native-central"


def _central(view: type, session: bool = True, **schema: Any) -> type:
    """Return the native version of a central step."""
    parameters = [SESSION] if session else []
    return native_view(view, tag=TAG, native_parameters=parameters, **schema)


NativeStartView = _central(
    StartView, session=False, responses={200: NativeCentralStartResponse}
)
NativeCodeView = _central(
    CodeView, session=False, responses={200: NativeCentralOpenedResponse}
)
NativeWorkspacesView = _central(WorkspacesView)
NativePasswordView = _central(PasswordView)
NativeEntryPassView = _central(EntryPassView)
NativeInvitationAcceptView = _central(InvitationAcceptView)
NativePasskeyOptionsView = _central(PasskeyOptionsView)
NativePasskeyVerifyView = _central(PasskeyVerifyView)
NativeForgetView = _central(ForgetView)
NativeForgetDeviceView = _central(
    ForgetDeviceView, session=False, native_request=NativeDeviceSerializer
)
#: Redeems a native pass inside the workspace (``api/native/v1/auth/enter/``).
NativeEnterView = native_view(EnterView, {200: NativeEnterResponse})
