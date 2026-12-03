"""Informative invitations of an e-mail, checked again on every read.

A candidate comes from a :class:`~..models.PendingInvitation` row. It is
listed only while all of this holds, read again each time:

- invitations are informative (``INVITATION_MODE``);
- the workspace exists, is active and its schema is in the database;
- inside it, the invitation is still pending (not accepted, revoked or
  expired) and its e-mail still is the one of the index;
- the e-mail has no account there yet (a member keeps the normal entry).

Anything else fails closed: the row is ignored. Expired rows, inactive
workspaces and workspaces already listed are dropped by the query itself;
``CENTRAL_MAX_WORKSPACES`` caps the entries that passed the checks, and the
rows read are bounded too (:data:`SCAN_FACTOR`). Like :mod:`.directory`, the
schema is checked before any read inside it (``schema_context`` on a missing
schema falls back to the public tables).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpRequest
from django.utils import timezone
from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_model,
    schema_context,
    schema_exists,
)

from tripaulx.accounts.models import Invitation
from tripaulx.accounts.services import invitations
from tripaulx.tenants.services.domains import workspace_url

from ..conf import app_settings
from ..models import PendingInvitation
from .emails import matches

#: Rows read per listing, as a multiple of ``CENTRAL_MAX_WORKSPACES``.
SCAN_FACTOR = 4


@dataclass(frozen=True)
class Invited:
    """A workspace and the pending invitation of the e-mail inside it."""

    workspace: Any
    invitation: Any

    @property
    def schema(self) -> str:
        """Schema name of the workspace."""
        return str(self.workspace.schema_name)


def _active_schemas() -> Any:
    """Schemas of the active workspaces (a subquery, public schema excluded)."""
    return (
        get_tenant_model()
        .objects.filter(is_active=True)
        .exclude(schema_name=get_public_schema_name())
        .values("schema_name")
    )


def _candidates(index: str, skip: set[str]) -> dict[str, set[str]]:
    """Return ``{schema: {invitation id}}`` of the rows worth checking.

    The database already drops expired rows, inactive workspaces and the
    ``skip`` schemas, so they cannot crowd a real invitation out. What is left
    is read up to ``SCAN_FACTOR`` times ``CENTRAL_MAX_WORKSPACES`` rows, newest
    first: bounded work even for a flooded address. The cap on the list
    itself is applied after the checks (:func:`invited_workspaces`).
    """
    found: dict[str, set[str]] = {}
    if not index or not invitations.informative():
        return found
    rows = (
        PendingInvitation.objects.filter(
            email_index=index,
            expires_at__gt=timezone.now(),
            workspace_schema__in=_active_schemas(),
        )
        .exclude(workspace_schema__in=skip)
        .order_by("-created_at")
        .values_list("workspace_schema", "invitation_id")
    )
    for schema, invitation_id in rows[: SCAN_FACTOR * _cap()]:
        found.setdefault(schema, set()).add(invitation_id)
    return found


def _cap() -> int:
    return max(1, int(app_settings.CENTRAL_MAX_WORKSPACES))


def _pks(ids: set[str]) -> list[Any]:
    found = []
    for value in ids:
        try:
            found.append(Invitation._meta.pk.to_python(value))
        except ValidationError:
            continue
    return found


def _pending(schema: str, ids: set[str], index: str) -> Any:
    """Return the newest pending invitation of ``index``'s e-mail in ``schema``."""
    if not schema_exists(schema):
        return None
    with schema_context(schema):
        rows = invitations.pending().filter(
            pk__in=_pks(ids), expires_at__gt=timezone.now()
        )
        for invitation in rows.order_by("-created_at"):
            email = invitation.email
            if matches(index, email) and not invitations.is_member(email):
                return invitation
    return None


def invited_workspaces(index: str, skip: set[str] | None = None) -> list[Invited]:
    """Return the workspaces inviting the e-mail of ``index``, by name.

    ``skip`` holds schemas already listed for the e-mail (an account there).
    """
    candidates = _candidates(index, set(skip or ()))
    if not candidates:
        return []
    workspaces = (
        get_tenant_model()
        .objects.filter(schema_name__in=candidates, is_active=True)
        .exclude(schema_name=get_public_schema_name())
        .order_by("name")
    )
    found = []
    for workspace in workspaces:
        schema = workspace.schema_name
        invitation = _pending(schema, candidates[schema], index)
        if invitation is not None:
            found.append(Invited(workspace=workspace, invitation=invitation))
            if len(found) >= _cap():
                break
    return found


def has_invitation(index: str) -> bool:
    """Whether the e-mail of ``index`` has at least one invitation listed."""
    return bool(invited_workspaces(index))


def find(index: str, public_id: Any) -> Invited | None:
    """Return the invitation of ``index``'s e-mail to the workspace with that id."""
    for invited in invited_workspaces(index):
        if str(invited.workspace.public_id) == str(public_id):
            return invited
    return None


def entry(request: HttpRequest, invited: Invited) -> dict[str, Any]:
    """Return the list entry of an invitation: the workspace, marked as such.

    ``role`` is the invited role; ``invitation`` carries the expiry and the
    name typed by whoever invited, which the client offers as a prefill.
    """
    return {
        "id": str(invited.workspace.public_id),
        "name": invited.workspace.name,
        "url": workspace_url(request, invited.workspace),
        "unlocked": False,
        "passkey": False,
        "role": invited.invitation.role,
        "invitation": {
            "expires_at": invited.invitation.expires_at,
            "full_name": invited.invitation.full_name,
        },
    }
