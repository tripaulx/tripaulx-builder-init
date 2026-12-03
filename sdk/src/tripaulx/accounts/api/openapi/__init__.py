"""OpenAPI documentation of the auth endpoints (drf-spectacular decorators).

Views stay thin: each one names its decorator here (``@openapi.LOGIN``)
instead of carrying the request, the response and every error inline.
"""

from .auth import (
    CONFIG,
    EMAIL_RESEND,
    EMAIL_VERIFY,
    INVITATION_ACCEPT,
    LOGIN,
    LOGIN_RESEND,
    LOGIN_VERIFY,
    PASSKEY_LIST,
    PASSKEY_LOGIN_BEGIN,
    PASSKEY_LOGIN_COMPLETE,
    PASSKEY_REGISTER_COMPLETE,
    PASSWORD_CHANGE,
    PASSWORD_RESET,
    PASSWORD_RESET_CONFIRM,
    REGISTER,
    SIGNUP,
    WORKSPACE_LOOKUP,
)
from .errors import errors
from .mfa import (
    PASSWORD_LOGIN_TOGGLE,
    RECOVERY_CODES_LEFT,
    RECOVERY_CODES_NEW,
    TOTP_CONFIRM,
    TOTP_DISABLE,
)
from .sessions import (
    LOGOUT,
    REFRESH,
    SESSION_LIST,
    SESSION_REVOKE,
    SESSION_REVOKE_OTHERS,
)

__all__ = [
    "CONFIG",
    "EMAIL_RESEND",
    "EMAIL_VERIFY",
    "INVITATION_ACCEPT",
    "LOGIN",
    "LOGIN_RESEND",
    "LOGIN_VERIFY",
    "LOGOUT",
    "PASSKEY_LIST",
    "PASSKEY_LOGIN_BEGIN",
    "PASSKEY_LOGIN_COMPLETE",
    "PASSKEY_REGISTER_COMPLETE",
    "PASSWORD_CHANGE",
    "PASSWORD_LOGIN_TOGGLE",
    "PASSWORD_RESET",
    "PASSWORD_RESET_CONFIRM",
    "RECOVERY_CODES_LEFT",
    "RECOVERY_CODES_NEW",
    "REFRESH",
    "REGISTER",
    "SESSION_LIST",
    "SESSION_REVOKE",
    "SESSION_REVOKE_OTHERS",
    "SIGNUP",
    "TOTP_CONFIRM",
    "TOTP_DISABLE",
    "WORKSPACE_LOOKUP",
    "errors",
]
