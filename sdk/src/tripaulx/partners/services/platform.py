"""Partners created by platform staff: workspace, partner row, owner invitation.

It took three commands before (``bootstrap_workspace``,
``create_workspace_admin``, ``make_partner``). Here it is one call, used by the
platform API (public schema, staff only) and by ``manage.py create_partner``:

- the workspace is provisioned like a partner's client: same slug rules, and a
  slug derived from the name when none is given;
- it is marked partner;
- the owner is invited with the role owner through the system path of the
  invitations (:func:`~tripaulx.accounts.services.invitations.create_for_platform`),
  since nobody of the new workspace exists to invite them. Accepting sets the
  password and records the e-mail proof, so the owner is listed at the central
  login.

Everything runs in one transaction. PostgreSQL DDL is transactional, so a
failure after the schema exists rolls it back with the rows, and the e-mail is
only sent after the commit: no orphan workspace stays. Nothing is ever dropped
by hand: a slug whose schema already exists is refused before anything is
created (``slug_taken``), so a schema that existed before can never be touched.

``actor`` is the staff user of the public schema, or a label for the server
operator (``"cli"``); both go to the audit trail.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django_tenants.utils import get_public_schema_name, schema_context

from tripaulx.accounts.models import Invitation
from tripaulx.central.services.emails import normalize_email
from tripaulx.tenants.models import Workspace
from tripaulx.tenants.services import audit
from tripaulx.tenants.services.provisioning import provision_workspace

from ..models import Partner
from .clients import free_slug
from .errors import PartnerError
from .owners import actor_email, invite_owner, resend_owner_invitation
from .registry import find_partner, list_partners, set_partner_active

__all__ = [
    "actor_email",
    "create_partner",
    "find_partner",
    "list_partners",
    "resend_owner_invitation",
    "set_partner_active",
]


def _clean(name: str, owner_email: str, owner_name: str) -> tuple[str, str, str]:
    """Validate the input; return the name, the e-mail and the owner's name."""
    name, owner_name = (name or "").strip(), " ".join((owner_name or "").split())
    if not name:
        raise PartnerError(_("Enter the workspace name."), field="name")
    if not owner_name:
        raise PartnerError(_("Enter the owner's name."), field="owner_name")
    try:
        validate_email(owner_email)
    except ValidationError as exc:
        raise PartnerError(
            _("Enter a valid e-mail address."),
            field="owner_email",
            code="invalid_email",
        ) from exc
    return name, normalize_email(owner_email), owner_name


def _slug_error(exc: ValidationError) -> PartnerError:
    """Turn a slug ``ValidationError`` into an error with its stable code."""
    code = next((e.code for e in exc.error_list if e.code), None) or "invalid_slug"
    return PartnerError(" ".join(exc.messages), field="slug", code=code)


def create_partner(
    *,
    name: str,
    owner_email: str,
    owner_name: str,
    slug: str | None = None,
    actor: Any,
    request: HttpRequest | None = None,
) -> Partner:
    """Create a partner workspace and invite its owner (see the module doc)."""
    name, email, owner_name = _clean(name, owner_email, owner_name)

    def setup(workspace: Workspace) -> Invitation:
        return invite_owner(
            workspace, email, full_name=owner_name, actor=actor, request=request
        )

    with schema_context(get_public_schema_name()):
        chosen = (slug or "").strip() or free_slug(name)
        try:
            with transaction.atomic():
                workspace, _invitation = provision_workspace(name, chosen, setup)
                partner = Partner.objects.create(workspace=workspace)
        except ValidationError as exc:
            raise _slug_error(exc) from exc
        audit.record(
            "partner.created",
            schema=workspace.schema_name,
            actor_email=actor_email(actor),
            request=request,
            owner=email,
        )
    return partner
