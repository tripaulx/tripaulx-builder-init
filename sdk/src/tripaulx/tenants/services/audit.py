"""Write the audit trail of a workspace (see :class:`~..models.WorkspaceEvent`).

One function, called by whatever crosses the border of a workspace: creating
it, granting or revoking access to it, entering it on someone else's behalf.
Recording never raises: a trail that cannot be written is logged, and the
action that was already carried out is not undone by it.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import DatabaseError, connection, transaction
from django.http import HttpRequest

from ..models import Workspace, WorkspaceEvent

logger = logging.getLogger(__name__)


def _client_ip(request: HttpRequest | None) -> str | None:
    """Return the client IP, preferring the first ``X-Forwarded-For`` entry."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def record(
    action: str,
    *,
    schema: str,
    actor_email: str = "",
    actor_schema: str | None = None,
    request: HttpRequest | None = None,
    **detail: Any,
) -> WorkspaceEvent | None:
    """Append an event about the workspace ``schema``.

    ``actor_schema`` defaults to the schema of the connection, which is where
    the actor's account lives when a view calls this.
    """
    origin = connection.schema_name if actor_schema is None else actor_schema
    try:
        with transaction.atomic():
            return WorkspaceEvent.objects.create(
                workspace=Workspace.objects.filter(schema_name=schema).first(),
                workspace_schema=schema,
                action=action[:48],
                detail=detail,
                actor_email=(actor_email or "")[:254],
                actor_schema=(origin or "")[:63],
                ip_address=_client_ip(request),
            )
    except DatabaseError:
        logger.exception("audit: could not record %s for %s", action, schema)
        return None


def events(schema: str) -> Any:
    """Return the events of ``schema``, newest first."""
    return WorkspaceEvent.objects.filter(workspace_schema=schema)
