"""Retention of the personal data of accounts (public and workspace schemas).

See :mod:`tripaulx.vault.services.personal_data.specs`. The users
themselves are never purged here: an account is removed by whoever manages
the workspace.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.db.models import Q

from tripaulx.vault.services.personal_data.specs import BOTH, Purge, delete_rows

from .conf import app_settings
from .models import AuthSession, Invitation, TrustedDevice


def purge_trusted_devices(now: datetime, dry_run: bool) -> int:
    """Devices expired, switched off or removed ``RETENTION_DAYS`` ago."""
    cutoff = now - timedelta(days=app_settings.TRUSTED_DEVICE_RETENTION_DAYS)
    old = (
        Q(expires_at__lt=cutoff)
        | Q(is_active=False, updated_at__lt=cutoff)
        | Q(deleted_at__lt=cutoff)
    )
    return delete_rows(TrustedDevice.all_objects.filter(old), dry_run)


def purge_invitations(now: datetime, dry_run: bool) -> int:
    """Invitations accepted, revoked or expired ``RETENTION_DAYS`` ago."""
    cutoff = now - timedelta(days=app_settings.INVITATION_RETENTION_DAYS)
    old = (
        Q(accepted_at__lt=cutoff)
        | Q(deleted_at__lt=cutoff)
        | Q(accepted_at__isnull=True, expires_at__lt=cutoff)
    )
    return delete_rows(Invitation.all_objects.filter(old), dry_run)


def purge_auth_sessions(now: datetime, dry_run: bool) -> int:
    """Sessions revoked, expired or idle ``SESSION_RETENTION_DAYS`` ago."""
    cutoff = now - timedelta(days=app_settings.SESSION_RETENTION_DAYS)
    old = (
        Q(revoked_at__lt=cutoff)
        | Q(expires_at__lt=cutoff)
        | Q(refresh_expires_at__lt=cutoff)
    )
    return delete_rows(AuthSession.all_objects.filter(old), dry_run)


PURGES = (
    Purge("accounts.trusted_devices", BOTH, purge_trusted_devices),
    Purge("accounts.invitations", BOTH, purge_invitations),
    Purge("accounts.auth_sessions", BOTH, purge_auth_sessions),
)
