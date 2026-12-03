"""Decorators of the account endpoints: request, response and errors."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema, inline_serializer

from ..serializers import (
    EmailCodeSerializer,
    EmailSerializer,
    InvitationAcceptSerializer,
    LoginSerializer,
    LoginVerifySerializer,
    PasskeyLoginBeginSerializer,
    PasskeyLoginCompleteSerializer,
    PasskeyRegisterSerializer,
    PasskeySerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    RegistrationSerializer,
    SignupSerializer,
    TicketSerializer,
)
from ..serializers.config import AuthConfigResponse, WorkspaceLookupResponse
from ..serializers.responses import (
    DetailResponse,
    LoginResponse,
    PasskeyLoginBeginResponse,
    PasswordChangedResponse,
    RegistrationResponse,
    SessionResponse,
    SignupResponse,
)
from .errors import errors

INVALID = ("invalid",)
#: A new person's name, e-mail or password refused (``identity.clean_person``).
PERSON = ("invalid", "password_rejected")
THROTTLED = {429: ("throttled",)}
NO_BEARER = {
    401: (
        "not_authenticated",
        "token_not_valid",
        "authentication_failed",
        "session_revoked",
    )
}
PASSKEY_LIST_RESPONSE = inline_serializer(
    "PasskeyList", {"passkeys": PasskeySerializer(many=True)}
)


def _post(request: object, ok: object, refusals: dict, status: int = 200) -> object:
    """Return ``extend_schema`` of a POST answering ``ok`` with ``status``."""
    responses = {status: ok, **errors({400: INVALID, **refusals})}
    return extend_schema(request=request, responses=responses)


CONFIG = extend_schema(responses=AuthConfigResponse)
WORKSPACE_LOOKUP = extend_schema(
    responses={200: WorkspaceLookupResponse, **errors({404: ("not_found",)})}
)
LOGIN = _post(
    LoginSerializer,
    LoginResponse,
    {
        401: ("invalid_credentials",),
        403: ("passkey_required", "email_verification_required", "login_forbidden"),
        **THROTTLED,
    },
)
LOGIN_VERIFY = _post(
    LoginVerifySerializer,
    SessionResponse,
    {400: ("invalid", "ticket_expired", "invalid_code", "totp_failed"), **THROTTLED},
)
LOGIN_RESEND = _post(TicketSerializer, DetailResponse, THROTTLED)
EMAIL_VERIFY = _post(
    EmailCodeSerializer,
    SessionResponse,
    {400: ("invalid", "invalid_code"), **THROTTLED},
)
EMAIL_RESEND = _post(EmailSerializer, DetailResponse, THROTTLED)
REGISTER = _post(
    RegistrationSerializer,
    RegistrationResponse,
    {400: PERSON, 403: ("permission_denied",), **THROTTLED},
    status=201,
)
SIGNUP = _post(
    SignupSerializer,
    SignupResponse,
    {400: PERSON, 403: ("permission_denied",), 404: ("not_found",), **THROTTLED},
    status=201,
)
INVITATION_ACCEPT = _post(
    InvitationAcceptSerializer,
    SessionResponse,
    {
        400: ("invalid", "membership_rejected", "password_rejected"),
        403: ("invitation_link_disabled",),
        **THROTTLED,
    },
    status=201,
)
PASSWORD_RESET = _post(EmailSerializer, DetailResponse, THROTTLED)
PASSWORD_RESET_CONFIRM = _post(
    PasswordResetConfirmSerializer,
    DetailResponse,
    {400: ("invalid", "invalid_code", "password_rejected"), **THROTTLED},
)
PASSWORD_CHANGE = _post(
    PasswordChangeSerializer,
    PasswordChangedResponse,
    {400: ("invalid", "password_rejected"), **NO_BEARER, **THROTTLED},
)
PASSKEY_LOGIN_BEGIN = _post(
    PasskeyLoginBeginSerializer, PasskeyLoginBeginResponse, THROTTLED
)
PASSKEY_LOGIN_COMPLETE = _post(
    PasskeyLoginCompleteSerializer,
    SessionResponse,
    {
        400: ("invalid", "passkey_failed"),
        401: ("invalid_credentials",),
        403: ("email_verification_required",),
        **THROTTLED,
    },
)
PASSKEY_REGISTER_COMPLETE = _post(
    PasskeyRegisterSerializer,
    PASSKEY_LIST_RESPONSE,
    {400: ("invalid", "passkey_failed"), **NO_BEARER},
    status=201,
)
PASSKEY_LIST = extend_schema(
    responses={200: PASSKEY_LIST_RESPONSE, **errors(NO_BEARER)}
)
