"""Confirm the identity of someone already signed in before a sensitive change.

Today: adding a trusted domain (it lets addresses outside the application
receive notices). Accepts the account's password OR one of its passkeys. When
the account is passkey-only (password login turned off), the password is not
accepted here either: otherwise it would come back through the back door.
"""

from __future__ import annotations

import json
from typing import Any

from django.http import HttpRequest
from django.utils.translation import gettext as _

from tripaulx.accounts.services import passkeys
from tripaulx.accounts.services.errors import PasskeyError

from .errors import IdentityNotConfirmed


def methods(user: Any) -> dict[str, bool]:
    """Which proofs this account can give."""
    return {
        "password": user.has_usable_password()
        and not passkeys.password_login_blocked(user),
        "passkey": user.passkeys.exists(),
    }


def passkey_options(user: Any, request: HttpRequest) -> dict[str, Any]:
    """Return a WebAuthn challenge restricted to the passkeys of THIS account."""
    if not user.passkeys.exists():
        raise IdentityNotConfirmed(_("Your account has no passkey registered."))
    ticket, options = passkeys.authentication_options(user, request=request)
    return {"ticket": ticket, "options": options}


def confirm(
    user: Any,
    *,
    request: HttpRequest,
    password: str = "",
    ticket: str = "",
    credential: dict[str, Any] | None = None,
) -> None:
    """Return quietly when the proof holds; else raise ``IdentityNotConfirmed``."""
    if credential:
        try:
            stored = passkeys.verify_authentication(
                ticket, json.dumps(credential), request=request
            )
        except PasskeyError as exc:
            raise IdentityNotConfirmed(str(exc)) from exc
        if stored.user_id != user.pk:
            raise IdentityNotConfirmed(_("Use a passkey of your own account."))
        return
    if not password:
        raise IdentityNotConfirmed(_("Confirm with your password or passkey."))
    if not methods(user)["password"]:
        raise IdentityNotConfirmed(
            _("Your account signs in with a passkey only. Use the passkey.")
        )
    if not user.check_password(password):
        raise IdentityNotConfirmed(_("Wrong password."))
