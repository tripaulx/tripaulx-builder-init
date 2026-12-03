"""CentralSession: an e-mail proven in one client, and what it unlocked.

It is state kept on the server, reached through an opaque token of which only
the hash is stored. It opens no workspace by itself: it only lets the central
side list the workspaces of the e-mail and mint entry passes for the ones the
person unlocked with the password or a passkey. ``unlocked`` maps a workspace
schema to the account that was unlocked (``uid``) and either a fingerprint of
its password hash (``fp``), so a changed password locks it again, or the
passkey that unlocked it (``via: "passkey"`` and ``cred``), so removing that
passkey locks it again. ``opened_by`` says whether a code was typed to open it
or a trusted device skipped the code: creating an account (an invitation)
needs the code.
"""

from __future__ import annotations

from datetime import timedelta
import secrets
from typing import Any

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import PersonalIPField, PersonalTextField

from .client import ClientFields
from .entry_pass import hash_token


class CentralSession(ClientFields):
    """A proven e-mail, valid for a few hours in the client that proved it."""

    class OpenedBy(models.TextChoices):
        """How the e-mail was proven when the session opened."""

        CODE = "code", _("e-mail code")
        DEVICE = "device", _("trusted device")

    token_hash = models.CharField(max_length=64, unique=True)
    email = models.CharField(
        _("e-mail"),
        max_length=254,
        blank=True,
        default="",
        help_text=_("No longer written: only the index is kept."),
    )
    email_index = models.CharField(
        _("e-mail index"),
        max_length=64,
        blank=True,
        default="",
        db_default="",
        db_index=True,
    )
    unlocked = models.JSONField(_("unlocked workspaces"), default=dict, blank=True)
    # Rows from before this column count as "device" (not a fresh code): the
    # steps that need a code just typed fail closed for them.
    opened_by = models.CharField(
        _("opened by"),
        max_length=8,
        choices=OpenedBy.choices,
        default=OpenedBy.DEVICE,
        db_default=OpenedBy.DEVICE,
        help_text=_("A code typed in this session, or a trusted device."),
    )
    issued_ip = PersonalIPField(_("issued from"), scope="platform")
    user_agent = PersonalTextField(
        _("user agent"), max_length=255, blank=True, scope="platform"
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    expires_at = models.DateTimeField(_("expires at"), db_index=True)

    class Meta:
        verbose_name = _("central session")
        verbose_name_plural = _("central sessions")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"CentralSession({self.pk})"

    @classmethod
    def open(cls, *, ttl: int, **fields: Any) -> tuple[CentralSession, str]:
        """Create a session and return it with its raw token, never stored."""
        raw = secrets.token_urlsafe(32)
        now = timezone.now()
        session = cls.objects.create(
            token_hash=hash_token(raw),
            created_at=now,
            expires_at=now + timedelta(seconds=ttl),
            **fields,
        )
        return session, raw

    @classmethod
    def find(cls, raw: str) -> CentralSession | None:
        """Return the unexpired session of a raw token, or ``None``."""
        if not raw:
            return None
        return cls.objects.filter(
            token_hash=hash_token(raw), expires_at__gt=timezone.now()
        ).first()

    @classmethod
    def purge_expired(cls) -> int:
        """Delete sessions expired more than ``CENTRAL_RETENTION_DAYS`` ago."""
        from ..conf import app_settings

        days = app_settings.CENTRAL_RETENTION_DAYS
        cutoff = timezone.now() - timedelta(days=days)
        deleted, _per_model = cls.objects.filter(expires_at__lt=cutoff).delete()
        return int(deleted)
