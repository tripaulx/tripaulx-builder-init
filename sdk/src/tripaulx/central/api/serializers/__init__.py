"""Serializers of the central login: input and (documented) output."""

from .input import (
    CentralCodeSerializer,
    CentralInvitationAcceptSerializer,
    CodeSerializer,
    DeviceSerializer,
    EnterSerializer,
    PasskeyUnlockSerializer,
    PasswordSerializer,
    StartSerializer,
    WorkspaceSerializer,
)
from .output import (
    CentralOpenedResponse,
    CentralPasskeyOptionsResponse,
    CentralStartResponse,
    CentralWorkspacesResponse,
    EnterResponse,
    EntryPassResponse,
    StaffWorkspacesResponse,
)

__all__ = [
    "CentralCodeSerializer",
    "CentralInvitationAcceptSerializer",
    "CentralOpenedResponse",
    "CentralPasskeyOptionsResponse",
    "CentralStartResponse",
    "CentralWorkspacesResponse",
    "CodeSerializer",
    "DeviceSerializer",
    "EnterResponse",
    "EnterSerializer",
    "EntryPassResponse",
    "PasskeyUnlockSerializer",
    "PasswordSerializer",
    "StaffWorkspacesResponse",
    "StartSerializer",
    "WorkspaceSerializer",
]
