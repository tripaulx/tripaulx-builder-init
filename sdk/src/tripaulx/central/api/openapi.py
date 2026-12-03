"""Decorators of the central login endpoints: request, response and errors."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from tripaulx.accounts.api.openapi import errors

from .serializers import (
    CentralCodeSerializer,
    CentralInvitationAcceptSerializer,
    CentralOpenedResponse,
    CentralPasskeyOptionsResponse,
    CentralStartResponse,
    CentralWorkspacesResponse,
    DeviceSerializer,
    EnterResponse,
    EnterSerializer,
    EntryPassResponse,
    PasskeyUnlockSerializer,
    PasswordSerializer,
    StaffWorkspacesResponse,
    StartSerializer,
    WorkspaceSerializer,
)

SESSION_HEADER = OpenApiParameter(
    "X-Central-Session",
    str,
    OpenApiParameter.HEADER,
    required=False,
    description="The central session token (in cookie mode: its HttpOnly cookie).",
)
EXPIRED = {401: ("session_expired",)}
STAFF = {
    401: ("not_authenticated", "token_not_valid"),
    403: ("permission_denied",),
    404: ("not_found",),
}
DONE = OpenApiResponse(description="Done.")


def _schema(request: object, ok: object, refusals: dict, **extra: object) -> object:
    """Return ``extend_schema`` answering ``ok`` (200, or the given status)."""
    status = extra.pop("status", 200)
    responses = {status: ok, **errors(refusals)}
    return extend_schema(request=request, responses=responses, **extra)


START = _schema(
    StartSerializer,
    CentralStartResponse,
    {400: ("invalid",), 429: ("too_many_codes", "throttled")},
)
CODE = _schema(
    CentralCodeSerializer,
    CentralOpenedResponse,
    {400: ("invalid", "invalid_code"), 429: ("code_locked", "throttled")},
)
WORKSPACES = _schema(
    None, CentralWorkspacesResponse, EXPIRED, parameters=[SESSION_HEADER]
)
PASSWORD = _schema(
    PasswordSerializer,
    CentralWorkspacesResponse,
    {
        400: ("invalid",),
        401: ("invalid_password", "session_expired"),
        429: ("locked", "throttled"),
    },
    parameters=[SESSION_HEADER],
)
PASSKEY_OPTIONS = _schema(
    WorkspaceSerializer,
    CentralPasskeyOptionsResponse,
    {400: ("invalid", "passkey_unavailable"), **EXPIRED, 429: ("locked",)},
    parameters=[SESSION_HEADER],
)
PASSKEY_VERIFY = _schema(
    PasskeyUnlockSerializer,
    CentralWorkspacesResponse,
    {
        400: ("invalid",),
        401: ("passkey_failed", "session_expired"),
        429: ("locked", "throttled"),
    },
    parameters=[SESSION_HEADER],
)
ENTRY_PASS = _schema(
    WorkspaceSerializer,
    EntryPassResponse,
    {400: ("invalid",), **EXPIRED, 403: ("password_required",)},
    parameters=[SESSION_HEADER],
)
FORGET = _schema(None, DONE, EXPIRED, status=204, parameters=[SESSION_HEADER])
FORGET_DEVICE = _schema(DeviceSerializer, DONE, {400: ("invalid",)}, status=204)
ENTER = _schema(
    EnterSerializer,
    EnterResponse,
    {400: ("invalid",), 401: ("pass_refused",), 404: ("not_found",)},
)
STAFF_WORKSPACES = _schema(None, StaffWorkspacesResponse, STAFF)
STAFF_ENTER = _schema(
    WorkspaceSerializer,
    EntryPassResponse,
    {400: ("invalid", "no_support_account"), **STAFF},
)
INVITATION_ACCEPT = _schema(
    CentralInvitationAcceptSerializer,
    CentralWorkspacesResponse,
    {
        400: ("invalid", "password_rejected", "invitation_invalid"),
        401: ("session_expired",),
        403: ("code_required",),
        404: ("not_found",),
        429: ("locked", "throttled"),
    },
    parameters=[SESSION_HEADER],
    description=(
        "Informative invitations only (`INVITATION_MODE`; 404 otherwise). "
        "Creates the account of an invitation entry of the list and leaves the "
        "workspace unlocked: call `enter/` next. Send the fields of "
        "`invitation_fields` (auth config) in the same body."
    ),
)
