"""Client workspaces created by a partner.

A client is an ordinary workspace: its own schema, its own users. What makes
it a client is the row that names its partner. The member who creates it gets
the first seat, as owner, so the workspace never starts without one.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django_tenants.utils import get_public_schema_name, schema_context

from tripaulx.accounts.models import Role
from tripaulx.central.services.emails import normalize_email
from tripaulx.tenants.services import audit
from tripaulx.tenants.services.provisioning import provision_workspace
from tripaulx.tenants.services.slugs import (
    MAX_LENGTH,
    is_slug_available,
    normalize_slug,
)

from ..models import Partner, PartnerClient
from . import seats
from .errors import PartnerError

#: How many numbered variants of a name are tried before giving up.
SLUG_TRIES = 50


def free_slug(name: str) -> str:
    """Return a free slug derived from ``name`` (``acme``, ``acme_2``...)."""
    base = normalize_slug(name)
    if len(base) < 3:
        base = f"{base}_ws".strip("_")
    for number in range(1, SLUG_TRIES + 1):
        suffix = "" if number == 1 else f"_{number}"
        candidate = f"{base[: MAX_LENGTH - len(suffix)]}{suffix}"
        if is_slug_available(candidate):
            return candidate
    raise PartnerError(_("Choose another name for this workspace."), field="name")


def create(
    partner: Partner,
    actor: Any,
    name: str,
    *,
    slug: str = "",
    request: HttpRequest | None = None,
) -> PartnerClient:
    """Create a client workspace of ``partner`` and seat ``actor`` as its owner."""
    name = (name or "").strip()
    if not name:
        raise PartnerError(_("Enter the workspace name."), field="name")
    seats.check_member(partner, actor)
    with transaction.atomic():
        with schema_context(get_public_schema_name()):
            try:
                workspace, _result = provision_workspace(name, slug or free_slug(name))
            except ValidationError as exc:
                raise PartnerError(" ".join(exc.messages), field="slug") from exc
            client = PartnerClient.objects.create(
                partner=partner,
                workspace=workspace,
                created_by_email=normalize_email(actor.email),
            )
        seats.grant(client, actor, role=Role.OWNER, actor=actor, request=request)
    audit.record(
        "partner.client_created",
        schema=workspace.schema_name,
        actor_email=actor.email,
        request=request,
        partner=partner.workspace.schema_name,
    )
    return client
