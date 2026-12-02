"""CentralSession: an e-mail proven in one client, and what it unlocked.

It is state kept on the server, reached through an opaque token of which only
the hash is stored. It opens no workspace by itself: it only lets the central
side list the workspaces of the e-mail and mint entry passes for the ones the
person unlocked with the password or a passkey. ``unlocked`` maps a workspace
schema to the account that was unlocked (``uid``) and either a fingerprint of
its password hash (``fp``), so a changed password locks it again, or the
passkey that unlocked it (``via: "passkey"`` and ``cred``), so removing that
passkey locks it again.
"""

from __future__ import annotations

from datetime import timedelta
import secrets
from typing import Any

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .entry_pass import hash_token


class CentralSession(models.Model):
    """A proven e-mail, valid for a few hours in the client that proved it."""

    token_hash = models.CharField(max_length=64, unique=True)
    email = models.CharField(_("e-mail"), max_length=254, db_index=True)
    unlocked = models.JSONField(_("unlocked workspaces"), default=dict, blank=True)
    issued_ip = models.GenericIPAddressField(_("issued from"), null=True, blank=True)
    user_agent = models.CharField(_("user agent"), max_length=255, blank=True)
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
        """Delete every expired session."""
        deleted, _per_model = cls.objects.filter(expires_at__lt=timezone.now()).delete()
        return int(deleted)
