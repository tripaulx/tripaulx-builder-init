"""Errors of the central login.

They are :class:`~tripaulx.accounts.services.errors.AccountsError` so the API
turns them into responses the same way, with a stable ``code``. Messages stay
vague on purpose: a refusal never says whether an address has a workspace or
why a pass failed. The codes are just as vague: the same code for an unknown
workspace and a wrong password, for example.
"""

from __future__ import annotations

from tripaulx.accounts.services.errors import AccountsError


class CentralError(AccountsError):
    """A step of the central login was refused."""


class CentralUnauthorized(CentralError):
    """No valid central session, or a wrong password."""

    status_code = 401
    code = "unauthorized"


class PasswordRequired(CentralError):
    """The workspace is not unlocked: its password must be typed first."""

    status_code = 403
    code = "password_required"


class CodeRequired(CentralError):
    """The step needs a session opened by a code typed now, not a trusted device.

    The client starts again without the device token (``require_code``).
    """

    status_code = 403
    code = "code_required"


class CentralLocked(CentralError):
    """Too many attempts; the caller must wait.

    ``retry_after`` (seconds), when known, goes in the body and in the
    ``Retry-After`` header.
    """

    status_code = 429
    code = "locked"


class PassRefused(CentralError):
    """An entry pass is not valid here. ``reason`` goes to the log only."""

    status_code = 401
    code = "pass_refused"

    def __init__(self, reason: str) -> None:
        """Keep the reason for the log; the message never names it."""
        from django.utils.translation import gettext as _

        super().__init__(_("Could not complete the sign-in. Sign in again."))
        self.reason = reason
