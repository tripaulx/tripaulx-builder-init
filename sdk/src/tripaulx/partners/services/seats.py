"""Seats: a partner member's own account inside a client workspace.

Granting a seat creates (or brings back) a user in the client schema with:

- the member's e-mail, and an e-mail proof derived from the member's own: the
  member already proved that mailbox in the partner workspace, and an owner or
  admin of the partner granted the seat. It is the one place a proof is not
  typed by the person, which is why it carries its own ``via``;
- **the same password record** as the member's account, so the password that
  opens the partner workspace opens the client too, with nothing new to
  remember. The record is kept in step by :mod:`.sync`.

All of this runs from inside the partner schema: the member is a user of that
schema, and the seat is only ever given to one of its own active members.

Seat e-mails are encrypted (platform key) and matched through their global
blind index: ``filter(email=...)`` compares indexes, never addresses.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _
from django_tenants.utils import schema_context

from tripaulx.accounts.models import Role
from tripaulx.accounts.services import passwords
from tripaulx.central.services import proofs
from tripaulx.central.services.emails import normalize_email
from tripaulx.tenants.services import audit

from ..models import Partner, PartnerClient, PartnerSeat
from .errors import PartnerError

VIA_SEAT = "partner_seat"


def of_client(client: PartnerClient) -> Any:
    """Return the active seats of ``client``."""
    return PartnerSeat.objects.filter(client=client, revoked_at__isnull=True)


def of_member(partner: Partner, member: Any) -> Any:
    """Return the active seats ``member`` holds in the clients of ``partner``."""
    return PartnerSeat.objects.select_related("client__workspace").filter(
        client__partner=partner,
        email=normalize_email(member.email),
        revoked_at__isnull=True,
    )


def check_member(partner: Partner, member: Any) -> None:
    """Refuse a member who cannot hold a seat yet."""
    here = partner.workspace.schema_name
    if connection.schema_name != here:
        raise PartnerError(_("Seats are granted from the partner workspace."))
    if not member.is_active:
        raise PartnerError(_("This member is deactivated."))
    if not member.has_usable_password():
        raise PartnerError(_("This member has to set a password first."))
    if not proofs.is_proven(member, here):
        raise PartnerError(
            _("This member has to confirm their e-mail by signing in once first.")
        )


def _account(member: Any, role: str, previous: PartnerSeat | None) -> Any:
    """Create or bring back the member's account in the current (client) schema."""
    users = get_user_model().objects
    existing = users.by_email(member.email).first()
    if existing is None:
        user = users.create_user(
            email=member.email,
            role=role,
            email_verified=True,
            first_name=member.first_name,
            last_name=member.last_name,
        )
    elif previous is not None and str(existing.pk) == previous.user_id:
        user = existing
        user.role, user.is_active = role, True
    else:
        raise PartnerError(_("This person is already a member of that workspace."))
    user.password = member.password
    user.save()
    proofs.record(user, VIA_SEAT)
    return user


def grant(
    client: PartnerClient,
    member: Any,
    *,
    role: str,
    actor: Any,
    request: HttpRequest | None = None,
) -> PartnerSeat:
    """Give ``member`` a seat in ``client`` with ``role``."""
    if role not in Role.values:
        raise PartnerError(_("Unknown role."))
    check_member(client.partner, member)
    email = normalize_email(member.email)
    history = PartnerSeat.objects.filter(client=client, email=email)
    if history.filter(revoked_at__isnull=True).exists():
        raise PartnerError(_("This member already has access to that workspace."))
    schema = client.workspace.schema_name
    with transaction.atomic():
        with schema_context(schema):
            user = _account(member, role, history.order_by("-created_at").first())
        seat = PartnerSeat.objects.create(
            client=client,
            email=email,
            member_id=str(member.pk),
            user_id=str(user.pk),
            role=role,
            granted_by_email=normalize_email(actor.email),
        )
    audit.record(
        "partner.seat_granted",
        schema=schema,
        actor_email=actor.email,
        request=request,
        email=email,
        role=role,
    )
    return seat


def _last_owner(user: Any) -> bool:
    """Whether ``user`` is the only active owner of the current schema."""
    if user.role != Role.OWNER or not user.is_active:
        return False
    others = get_user_model().objects.filter(role=Role.OWNER, is_active=True)
    return not others.exclude(pk=user.pk).exists()


def revoke(
    seat: PartnerSeat,
    *,
    actor: Any,
    request: HttpRequest | None = None,
    force: bool = False,
) -> None:
    """Take the seat away: the account is deactivated and its sessions end.

    The only owner of a client is kept unless ``force`` (the member left the
    partner): grant an owner seat to someone else first.
    """
    schema = seat.client.workspace.schema_name
    with transaction.atomic():
        with schema_context(schema):
            user = get_user_model().objects.filter(pk=seat.user_id).first()
            if user is not None:
                if not force and _last_owner(user):
                    raise PartnerError(_("The workspace needs at least one owner."))
                user.is_active = False
                user.save(update_fields=["is_active"])
                passwords.end_sessions(user)
        seat.revoked_at = timezone.now()
        seat.revoked_by_email = normalize_email(getattr(actor, "email", ""))
        seat.save(update_fields=["revoked_at", "revoked_by_email"])
    audit.record(
        "partner.seat_revoked",
        schema=schema,
        actor_email=getattr(actor, "email", ""),
        request=request,
        email=seat.email,
    )
