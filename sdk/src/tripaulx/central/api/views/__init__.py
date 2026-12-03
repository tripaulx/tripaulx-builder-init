"""Views of the central login."""

from .enter import EnterView
from .invitations import InvitationAcceptView
from .login import CodeView, ForgetDeviceView, StartView
from .passkey import PasskeyOptionsView, PasskeyVerifyView
from .staff import StaffEnterView, StaffWorkspacesView
from .workspaces import EntryPassView, ForgetView, PasswordView, WorkspacesView

__all__ = [
    "CodeView",
    "EnterView",
    "EntryPassView",
    "ForgetDeviceView",
    "ForgetView",
    "InvitationAcceptView",
    "PasskeyOptionsView",
    "PasskeyVerifyView",
    "PasswordView",
    "StaffEnterView",
    "StaffWorkspacesView",
    "StartView",
    "WorkspacesView",
]
