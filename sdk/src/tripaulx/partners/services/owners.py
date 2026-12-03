"""The owners of a partner workspace, seen and invited from the public schema.

Platform staff are not users of the partner workspace, so the owner is invited
through the system path of the invitations, and what staff see of the owners
is read inside the partner's schema: who joined, and whose invitation is still
waiting.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django_tenants.utils import schema_context, schema_exists

from tripaulx.accounts.models import Invitation, Role
from tripaulx.accounts.services import invitations
from tripaulx.accounts.services.errors import NotFound
from tripaulx.core.conf import app_settings as core_settings
from tripaulx.tenants.models import Workspace
from tripaulx.tenants.services import audit
from tripaulx.tenants.services.domains import workspace_url

from ..models import Partner
from .errors import PartnerError


def actor_email(actor: Any) -> str:
    """Return the e-mail of a staff user, or the label of an operator."""
    return str(getattr(actor, "email", "") or actor or "")[:254]


def _inviter(actor: Any) -> str:
    """Who the invitation e-mail names: the staff e-mail, else the platform."""
    label = actor_email(actor)
    return label if "@" in label else str(core_settings.APP_NAME)


def invite_owner(
    workspace: Workspace,
    email: str,
    *,
    full_name: str,
    actor: Any,
    request: HttpRequest | None,
) -> Invitation:
    """Invite ``email`` as owner of ``workspace``; the link goes to its address.

    Earlier pending invitations of that address are replaced in the same
    transaction; the e-mail leaves after the commit.
    """
    with transaction.atomic(), schema_context(workspace.schema_name):
        return invitations.create_for_platform(
            email,
            Role.OWNER,
            inviter=_inviter(actor),
            origin=workspace_url(request, workspace),
            workspace=workspace.name,
            full_name=full_name,
        )


def owners(workspace: Workspace) -> list[dict[str, Any]]:
    """Return ``[{email, accepted}]``: owners who joined, then pending invites."""
    if not schema_exists(workspace.schema_name):
        return []
    with schema_context(workspace.schema_name):
        joined = sorted(
            get_user_model()
            .objects.filter(role=Role.OWNER, is_active=True)
            .values_list("email", flat=True),
            key=str.casefold,
        )
        waiting = sorted(
            invitations.pending()
            .filter(role=Role.OWNER)
            .exclude(email__in=joined)
            .values_list("email", flat=True),
            key=str.casefold,
        )
        return [{"email": email, "accepted": True} for email in joined] + [
            {"email": email, "accepted": False} for email in dict.fromkeys(waiting)
        ]


def resend_owner_invitation(
    partner: Partner, *, actor: Any, request: HttpRequest | None = None
) -> Invitation:
    """Send the owner's invitation again, with a new link and a new deadline.

    The old link stops working. Refused once an owner joined: from then on the
    owners of the workspace invite whoever they want, and their own pending
    invitations are theirs (only one the platform issued, with no
    ``invited_by``, is ever sent again).
    """
    workspace = partner.workspace
    with schema_context(workspace.schema_name):
        if get_user_model().objects.filter(role=Role.OWNER).exists():
            raise PartnerError(
                _("The owner already joined this workspace."), code="owner_joined"
            )
        last = (
            invitations.pending()
            .filter(role=Role.OWNER, invited_by__isnull=True)
            .order_by("-created_at")
            .first()
        )
    if last is None:
        raise NotFound(
            _("There is no invitation to send again."), code="invitation_not_found"
        )
    invitation = invite_owner(
        workspace, last.email, full_name=last.full_name, actor=actor, request=request
    )
    audit.record(
        "partner.invitation_resent",
        schema=workspace.schema_name,
        actor_email=actor_email(actor),
        request=request,
        owner=last.email,
    )
    return invitation
