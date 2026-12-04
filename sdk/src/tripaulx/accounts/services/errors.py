"""Exceptions raised by account services.

Every error carries a user-facing (translated) message, an HTTP status the
API answers with, a stable machine-readable ``code`` and optional extra fields
for the response body. Views never catch them one by one: the base API view
turns any :class:`AccountsError` into ``{"detail", "code", **extra}``.

``code`` is part of the API contract: clients branch on it, never on the
translated ``detail``. Each class has a default; a raise site may pass a more
precise one (``raise LoginError(msg, code="ticket_expired")``).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _


class AccountsError(Exception):
    """Base class: a failed account operation with a message for the user."""

    status_code = 400
    code = "invalid"

    def __init__(self, message: Any, *, code: str | None = None, **extra: Any) -> None:
        """Store the message, the code and extra response fields."""
        super().__init__(str(message))
        self.message = str(message)
        if code is not None:
            self.code = code
        self.extra = extra


class NotFound(AccountsError):
    """The object does not exist (or belongs to someone else)."""

    status_code = 404
    code = "not_found"


class CodeError(AccountsError):
    """An e-mail code is missing, expired, exhausted or wrong."""

    code = "invalid_code"


class RecoveryCodeError(AccountsError):
    """A recovery code is invalid or was already used."""

    code = "invalid_code"


class TotpError(AccountsError):
    """The authenticator-app flow failed."""

    code = "totp_failed"


class PasskeyError(AccountsError):
    """The passkey flow failed or a passkey rule was broken."""

    code = "passkey_failed"


class PasswordError(AccountsError):
    """A password reset or change failed."""

    code = "password_rejected"


class LoginError(AccountsError):
    """Login refused (bad credentials, expired ticket...)."""

    code = "login_failed"


class InvalidCredentials(LoginError):
    """Wrong e-mail or password."""

    status_code = 401
    code = "invalid_credentials"


class LoginForbidden(LoginError):
    """Correct password, but this way in is closed (passkey-only, unverified)."""

    status_code = 403
    code = "login_forbidden"


class MembershipError(AccountsError):
    """A member or invitation rule was broken."""

    code = "membership_rejected"


class MembershipForbidden(MembershipError):
    """The actor lacks the role needed for this change."""

    status_code = 403
    code = "forbidden"


class InvitationLinkDisabled(MembershipError):
    """Invitations are informative: no link or token creates an account."""

    status_code = 403
    code = "invitation_link_disabled"


class SignupError(AccountsError):
    """Workspace signup failed validation."""


class ValueTaken(SignupError):
    """A unique personal value (the tax id) belongs to another account.

    Same answer as any :class:`SignupError`; the class lets a caller count
    it (the central login counts it toward its lockout, so the answer cannot
    be used to probe who holds a value).
    """


class SessionRevoked(AccountsError):
    """The session ended: revoked, signed out, or its refresh token reused."""

    status_code = 401
    code = "session_revoked"


class SessionExpired(SessionRevoked):
    """The session reached its maximum age, or its refresh token expired."""

    code = "session_expired"


class NativeRefused(AccountsError):
    """A native route refused the request before reading it (see ``native``)."""

    default_message: Any = ""

    def __init__(self, message: Any = None, **extra: Any) -> None:
        """Use the class's message unless one is given."""
        super().__init__(message or self.default_message, **extra)


class BrowserNotAllowed(NativeRefused):
    """A browser called a native route (it sent ``Origin`` or ``Sec-Fetch-*``)."""

    status_code = 403
    code = "browser_not_allowed"
    default_message = _("This route is for native apps; browsers use the web API.")


class InstallationRequired(NativeRefused):
    """A native route was called without a valid ``X-Installation-Id``."""

    code = "installation_id_required"
    default_message = _("Send the installation id of the app (X-Installation-Id).")


class ClientUpdateRequired(NativeRefused):
    """The app is older than ``NATIVE_MIN_VERSIONS`` allows for its platform."""

    status_code = 426
    code = "client_update_required"
    default_message = _("This version of the app is no longer supported. Update it.")
