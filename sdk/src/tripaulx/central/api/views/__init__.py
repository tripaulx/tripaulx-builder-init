"""Views of the central login."""

from .enter import EnterView
from .login import CodeView, ForgetDeviceView, StartView
from .staff import StaffEnterView, StaffWorkspacesView
from .workspaces import EntryPassView, ForgetView, PasswordView, WorkspacesView

__all__ = [
    "CodeView",
    "EnterView",
    "EntryPassView",
    "ForgetDeviceView",
    "ForgetView",
    "PasswordView",
    "StaffEnterView",
    "StaffWorkspacesView",
    "StartView",
    "WorkspacesView",
]
