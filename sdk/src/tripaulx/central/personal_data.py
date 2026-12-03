"""Personal data of the central login: index-only columns, retention, reindex.

See :mod:`tripaulx.vault.services.personal_data.specs`. Every table here is
in the public schema.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from tripaulx.vault.services.personal_data.specs import (
    PUBLIC,
    IndexOnly,
    Purge,
    Reindex,
    delete_rows,
)

from .conf import app_settings
from .models import (
    CentralCode,
    CentralDevice,
    CentralSession,
    EntryPass,
    PendingInvitation,
)
from .services.invitation_index import reindex_invitations
from .services.proof_index import reindex_proofs

INDEX_ONLY = (
    IndexOnly("tpsdk_central.CentralCode"),
    IndexOnly("tpsdk_central.CentralSession"),
    IndexOnly("tpsdk_central.CentralDevice"),
    IndexOnly("tpsdk_central.EmailProof"),
    IndexOnly("tpsdk_central.EntryPass"),
)


def _expired(model: Any, now: datetime, days: float) -> Any:
    return model.objects.filter(expires_at__lt=now - timedelta(days=days))


def purge_codes(now: datetime, dry_run: bool) -> int:
    """Codes expired more than a day ago."""
    return delete_rows(_expired(CentralCode, now, 1), dry_run)


def purge_sessions(now: datetime, dry_run: bool) -> int:
    """Sessions expired more than ``CENTRAL_RETENTION_DAYS`` ago (IP, agent)."""
    days = app_settings.CENTRAL_RETENTION_DAYS
    return delete_rows(_expired(CentralSession, now, days), dry_run)


def purge_devices(now: datetime, dry_run: bool) -> int:
    """Trusted browsers expired more than ``CENTRAL_RETENTION_DAYS`` ago."""
    days = app_settings.CENTRAL_RETENTION_DAYS
    return delete_rows(_expired(CentralDevice, now, days), dry_run)


def purge_passes(now: datetime, dry_run: bool) -> int:
    """Entry passes expired more than a day ago (they live 60 seconds)."""
    return delete_rows(_expired(EntryPass, now, 1), dry_run)


def purge_invitations(now: datetime, dry_run: bool) -> int:
    """Invitation hints whose invitation expired (the hint has no other use)."""
    return delete_rows(_expired(PendingInvitation, now, 0), dry_run)


PURGES = (
    Purge("central.codes", PUBLIC, purge_codes),
    Purge("central.sessions", PUBLIC, purge_sessions),
    Purge("central.devices", PUBLIC, purge_devices),
    Purge("central.passes", PUBLIC, purge_passes),
    Purge("central.invitations", PUBLIC, purge_invitations),
)

REINDEX = (
    Reindex("tpsdk_central.EmailProof", PUBLIC, reindex_proofs),
    Reindex("tpsdk_central.PendingInvitation", PUBLIC, reindex_invitations),
)
