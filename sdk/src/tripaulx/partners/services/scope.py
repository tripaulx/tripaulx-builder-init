"""Who the partner of this request is: the schema it was routed to.

Never a parameter. A partner only ever sees the clients whose row points at
it, so a request cannot name its way into another partner's workspaces.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.utils.translation import gettext as _

from tripaulx.accounts.services.errors import NotFound

from ..models import Partner, PartnerClient


def current_partner() -> Partner | None:
    """Return the active partner whose workspace is the current schema."""
    return (
        Partner.objects.select_related("workspace")
        .filter(
            workspace__schema_name=connection.schema_name,
            workspace__is_active=True,
            is_active=True,
        )
        .first()
    )


def clients(partner: Partner) -> Any:
    """Return the client workspaces of ``partner``."""
    return PartnerClient.objects.select_related("workspace").filter(partner=partner)


def client(partner: Partner, public_id: Any) -> PartnerClient:
    """Return the client of ``partner`` with that public id, or 404."""
    found = clients(partner).filter(workspace__public_id=public_id).first()
    if found is None:
        raise NotFound(_("Workspace not found."))
    return found
