"""The partners as platform staff see them: list, find, switch on and off."""

from __future__ import annotations

from typing import Any

from django.db.models import Count, QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext as _

from tripaulx.accounts.services.errors import NotFound
from tripaulx.tenants.services import audit

from ..models import Partner
from .owners import actor_email


def list_partners() -> QuerySet[Partner]:
    """Return every partner by name, with ``client_count`` annotated."""
    return (
        Partner.objects.select_related("workspace")
        .annotate(client_count=Count("clients"))
        .order_by("workspace__name")
    )


def find_partner(public_id: Any) -> Partner:
    """Return the partner whose workspace has that public id, or 404."""
    found = list_partners().filter(workspace__public_id=public_id).first()
    if found is None:
        raise NotFound(_("Partner not found."))
    return found


def set_partner_active(
    partner: Partner,
    active: bool,
    *,
    actor: Any,
    request: HttpRequest | None = None,
) -> Partner:
    """Switch the partner on or off (idempotent; a change goes to the trail).

    Off hides the partner endpoints in its workspace; its clients and seats
    are left as they are, like ``make_partner --off``.
    """
    if partner.is_active != active:
        partner.is_active = active
        partner.save(update_fields=["is_active"])
        audit.record(
            "partner.activated" if active else "partner.deactivated",
            schema=partner.workspace.schema_name,
            actor_email=actor_email(actor),
            request=request,
        )
    return partner
