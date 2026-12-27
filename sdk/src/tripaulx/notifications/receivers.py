"""A session that ends takes its push device with it."""

from __future__ import annotations

from typing import Any

from django.dispatch import receiver

from tripaulx.accounts.signals import session_revoked
from tripaulx.core.throttling import current_schema

from .services import devices


@receiver(session_revoked, dispatch_uid="tpsdk_notifications_drop_devices")
def drop_devices(sender: Any, session_ids: list[str], **kwargs: Any) -> None:
    """Forget the push tokens of the sessions that ended (workspaces only)."""
    # The public schema has sessions (platform staff) but not these tables.
    if current_schema() != "public":
        devices.drop_sessions(session_ids)
