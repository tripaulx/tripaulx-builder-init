"""Write the audit trail of a workspace (see :class:`~..models.WorkspaceEvent`).

One function, called by whatever crosses the border of a workspace: creating
it, granting or revoking access to it, entering it on someone else's behalf.
Recording never raises: a trail that cannot be written is logged, and the
action that was already carried out is not undone by it.

The actor's e-mail, the detail and the IP are encrypted by the model fields
(platform key); nothing here handles keys.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import DatabaseError, connection, transaction
from django.http import HttpRequest

from tripaulx.vault.pii.network import client_ip

from ..models import Workspace, WorkspaceEvent

logger = logging.getLogger(__name__)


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
                ip_address=client_ip(request),
            )
    except DatabaseError:
        logger.exception("audit: could not record %s for %s", action[:48], schema)
        return None


def events(schema: str) -> Any:
    """Return the events of ``schema``, newest first."""
    return WorkspaceEvent.objects.filter(workspace_schema=schema)
