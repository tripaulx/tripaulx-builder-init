"""Decorators of the second-factor settings and the password-login toggle."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema

from ..serializers import (
    CodeSerializer,
    PasswordLoginToggleSerializer,
    RecoveryCodesSerializer,
    UserSerializer,
)
from ..serializers.mfa import (
    RecoveryCodesLeftResponse,
    RecoveryCodesResponse,
    TotpConfirmedResponse,
    TotpStatusResponse,
)
from .errors import errors
from .sessions import NO_BEARER, THROTTLED

TOTP_REFUSED = {400: ("invalid", "totp_failed", "invalid_code"), **THROTTLED}

RECOVERY_CODES_LEFT = extend_schema(
    request=None, responses={200: RecoveryCodesLeftResponse, **errors(NO_BEARER)}
)
RECOVERY_CODES_NEW = extend_schema(
    request=RecoveryCodesSerializer,
    responses={
        201: RecoveryCodesResponse,
        **errors({400: ("invalid",), **NO_BEARER}),
    },
)
TOTP_CONFIRM = extend_schema(
    request=CodeSerializer,
    responses={201: TotpConfirmedResponse, **errors({**TOTP_REFUSED, **NO_BEARER})},
)
TOTP_DISABLE = extend_schema(
    request=CodeSerializer,
    responses={200: TotpStatusResponse, **errors({**TOTP_REFUSED, **NO_BEARER})},
)
PASSWORD_LOGIN_TOGGLE = extend_schema(
    request=PasswordLoginToggleSerializer,
    responses={
        200: UserSerializer,
        **errors({400: ("invalid", "passkey_failed"), **NO_BEARER}),
    },
)
