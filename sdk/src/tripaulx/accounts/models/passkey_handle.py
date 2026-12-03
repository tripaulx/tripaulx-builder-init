"""PasskeyHandle: the opaque WebAuthn user handle of an account.

An authenticator keeps one passkey per ``(RP ID, user handle)``. Primary keys
repeat in every schema, so a handle built from the primary key makes "user 1"
of two workspaces sharing an RP ID (path routing, or a pinned
``WEBAUTHN_RP_ID``) the same person to the authenticator: registering in one
replaces the passkey of the other. The handle here is 32 random bytes
(stored as base64url), one per account, and says nothing about the account.

Passkeys registered before it carry the legacy handle ``str(pk)``; they keep
working (see ``services.passkeys.handles``).
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel


class PasskeyHandle(BaseModel):
    """The random WebAuthn user handle of one account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="passkey_handle",
        verbose_name=_("user"),
    )
    # base64url of 32 random bytes (43 characters).
    handle = models.CharField(_("user handle"), max_length=64, unique=True)

    class Meta:
        verbose_name = _("passkey user handle")
        verbose_name_plural = _("passkey user handles")

    def __str__(self) -> str:
        return f"PasskeyHandle({self.user_id})"
