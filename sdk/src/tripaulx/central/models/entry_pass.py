"""EntryPass: single-use pass from the central login into ONE workspace.

The central side never issues a token of a workspace. It mints this pass and
the client delivers it to the workspace, which checks everything again and
issues its own tokens. That is why the pass:

- is valid for a single ``target_schema`` and for a few seconds;
- stores only the hash of the token (the raw token never touches the
  database);
- carries the user id **of the target schema** and the e-mail (its global
  blind index, never the address): both must match on redemption (an id
  alone points at another person elsewhere);
- is burned by a conditional ``UPDATE``: of two concurrent redemptions only
  one goes through;
- has a kind, read from the database and never from the request: a member's
  own account, or platform staff entering the support account;
- records how a member unlocked the workspace (password or passkey, and which
  passkey), so the workspace checks that way in is still open;
- may be bound to the browser that asked for it (``bind_hash``, see
  ``services.pass_binding``): then only that browser redeems it.

It is a table, not a cache entry: a cache may be per process and holds no
record of what was issued.
"""

from __future__ import annotations

from datetime import timedelta
import hashlib
import secrets
from typing import Any

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalIPField,
    PersonalTextField,
)

from .client import ClientFields


def hash_token(raw: str) -> str:
    """Return the SHA-256 of a raw token, in hexadecimal."""
    return hashlib.sha256((raw or "").encode()).hexdigest()


class EntryPass(ClientFields):
    """One-time pass. Always redeem through :meth:`consume`."""

    class Kind(models.TextChoices):
        """Whose account the pass opens."""

        MEMBER = "member", _("The person's own account")
        STAFF = "staff", _("Platform staff, in the support account")

    class Method(models.TextChoices):
        """How the member unlocked the workspace in the central login."""

        PASSWORD = "password", _("Password")
        PASSKEY = "passkey", _("Passkey")

    token_hash = models.CharField(max_length=64, unique=True)
    target_schema = models.CharField(_("target schema"), max_length=63)
    user_id = models.CharField(
        _("user id"), max_length=64, help_text=_("Primary key in the target schema.")
    )
    email = models.CharField(
        _("e-mail"),
        max_length=254,
        blank=True,
        default="",
        help_text=_("No longer written: only the index is kept."),
    )
    email_index = models.CharField(
        _("e-mail index"), max_length=64, blank=True, default="", db_default=""
    )
    kind = models.CharField(
        _("kind"), max_length=16, choices=Kind.choices, default=Kind.MEMBER
    )
    actor_email = PersonalTextField(
        _("requested by"),
        max_length=254,
        blank=True,
        scope="platform",
        index="actor_email_index",
        help_text=_("Staff member who asked for a staff pass."),
    )
    actor_email_index = BlindIndexField(
        source="actor_email", purpose="email", scope="platform"
    )
    method = models.CharField(
        _("method"), max_length=16, choices=Method.choices, default=Method.PASSWORD
    )
    credential_id = models.CharField(
        _("credential ID"),
        max_length=400,
        blank=True,
        help_text=_("Passkey that unlocked the workspace."),
    )
    bind_hash = models.CharField(
        _("browser binding"), max_length=64, blank=True, default="", db_default=""
    )
    issued_ip = PersonalIPField(_("issued from"), scope="platform")
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    expires_at = models.DateTimeField(_("expires at"), db_index=True)
    consumed_at = models.DateTimeField(_("consumed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("entry pass")
        verbose_name_plural = _("entry passes")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"EntryPass({self.target_schema}, id={self.pk})"

    @classmethod
    def mint(cls, *, ttl: int, **fields: Any) -> str:
        """Create the pass and return the raw token (256 bits), never stored."""
        raw = secrets.token_urlsafe(32)
        now = timezone.now()
        cls.objects.create(
            token_hash=hash_token(raw),
            created_at=now,
            expires_at=now + timedelta(seconds=ttl),
            **fields,
        )
        return raw

    @classmethod
    def consume(cls, raw: str) -> EntryPass | None:
        """Burn the pass atomically and return it; ``None`` if it is not valid."""
        if not raw:
            return None
        now = timezone.now()
        digest = hash_token(raw)
        burned = cls.objects.filter(
            token_hash=digest, consumed_at__isnull=True, expires_at__gt=now
        ).update(consumed_at=now)
        if burned != 1:
            return None
        return cls.objects.get(token_hash=digest)

    @classmethod
    def purge_expired(cls, *, older_than_hours: int = 24) -> int:
        """Delete passes that expired more than ``older_than_hours`` ago."""
        cutoff = timezone.now() - timedelta(hours=older_than_hours)
        deleted, _per_model = cls.objects.filter(expires_at__lt=cutoff).delete()
        return int(deleted)
