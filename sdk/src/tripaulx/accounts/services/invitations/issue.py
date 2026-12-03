"""Create, list and revoke invitations; e-mail them.

Two ways to invite:

- :func:`create`: a member of the workspace invites (the API of the owners and
  admins). Only an owner may grant the owner role.
- :func:`create_for_platform`: the platform itself invites, on behalf of
  platform staff or the server operator, who are not users of the workspace
  (e.g. the first owner of a partner workspace). No member is involved, so no
  member rule applies; it is never reachable from a workspace view.

The database keeps the sha256 of a random token. In link mode the raw token
travels in the e-mailed link; in informative mode it is never sent anywhere
(the column stays unique and filled, so nothing changes in the schema) and
the e-mail names the central login page instead (see :mod:`.modes`).
"""

from __future__ import annotations

from datetime import timedelta
import hashlib
import secrets
from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from ...conf import app_settings
from ...models import Invitation, Role
from ...models.invitation import FULL_NAME_MAX
from ...signals import invitation_closed, invitation_issued
from .. import notifications
from ..errors import MembershipError, MembershipForbidden, NotFound
from . import modes


def hash_token(token: str) -> str:
    """Return the sha256 (hex) of a raw invitation token."""
    return hashlib.sha256((token or "").encode()).hexdigest()


def is_member(email: str) -> bool:
    """Whether a user with ``email`` already exists in this workspace."""
    return get_user_model().objects.by_email(email).exists()


def pending() -> QuerySet[Invitation]:
    """Invitations not accepted nor revoked (expired ones included)."""
    return Invitation.objects.filter(accepted_at__isnull=True)


def close(invitation: Invitation, reason: str) -> bool:
    """Revoke ``invitation`` if still pending (soft delete); say whether it was.

    A conditional update, so an acceptance or a revocation that won a race is
    never undone or announced twice: ``invitation_closed`` only follows the
    update that closed it.
    """
    now = timezone.now()
    closed = Invitation.objects.filter(
        pk=invitation.pk, accepted_at__isnull=True, deleted_at__isnull=True
    ).update(deleted_at=now, updated_at=now)
    if closed:
        invitation.deleted_at = now
        invitation_closed.send(sender=Invitation, invitation=invitation, reason=reason)
    return bool(closed)


def _mail(invitation: Invitation, token: str, **context: Any) -> None:
    """E-mail the link (link mode) or the notice (informative mode)."""
    origin = context.pop("origin")
    if modes.informative():
        notifications.send_invitation_notice(
            invitation.email,
            url=modes.entry_url(origin),
            role=invitation.role,
            **context,
        )
        return
    url = app_settings.INVITATION_ACCEPT_URL.format(origin=origin, token=token)
    notifications.send_invitation(invitation.email, url=url, **context)


def _issue(
    email: str,
    role: str,
    *,
    invited_by: Any,
    inviter: str,
    origin: str,
    workspace: str,
    full_name: str = "",
    on_commit: bool = False,
) -> Invitation:
    """Store the invitation and e-mail it (``on_commit``: after commit)."""
    if role not in Role.values:
        raise MembershipError(_("Unknown role."))
    if is_member(email):
        raise MembershipError(_("This person is already a member."))
    token = secrets.token_urlsafe(32)
    ttl = int(app_settings.INVITATION_TTL_SECONDS)
    with transaction.atomic():
        for previous in pending().filter(email__iexact=email):
            close(previous, "replaced")
        invitation = Invitation.objects.create(
            email=email,
            role=role,
            full_name=" ".join((full_name or "").split())[:FULL_NAME_MAX],
            token_hash=hash_token(token),
            invited_by=invited_by,
            expires_at=timezone.now() + timedelta(seconds=ttl),
        )
        invitation_issued.send(sender=Invitation, invitation=invitation)
    context = {
        "origin": origin,
        "inviter": inviter,
        "workspace": workspace,
        "days": max(1, ttl // 86400),
    }

    def send() -> None:
        _mail(invitation, token, **context)

    if on_commit:
        transaction.on_commit(send, robust=True)
    else:
        send()
    return invitation


def _normalize(email: str) -> str:
    """Return the e-mail in the form invitations are stored."""
    return str(get_user_model().objects.normalize_email(email)).lower()


def create(
    actor: Any,
    email: str,
    role: str,
    *,
    origin: str,
    workspace: str,
    full_name: str = "",
) -> Invitation:
    """Invite ``email`` with ``role`` and e-mail the invitation.

    ``actor`` is the member who invites. A new invitation replaces the pending
    ones of the same address.
    """
    if role == Role.OWNER and actor.role != Role.OWNER:
        raise MembershipForbidden(_("Only an owner can grant the owner role."))
    return _issue(
        _normalize(email),
        role,
        invited_by=actor,
        inviter=getattr(actor, "email", ""),
        origin=origin,
        workspace=workspace,
        full_name=full_name,
    )


def create_for_platform(
    email: str,
    role: str,
    *,
    inviter: str,
    origin: str,
    workspace: str,
    full_name: str = "",
) -> Invitation:
    """Invite ``email`` on behalf of the platform (no member of the workspace).

    The system path: for services run by platform staff or the server
    operator, never by a workspace view. ``invited_by`` stays empty and
    ``inviter`` is the text the e-mail names as the one who invites. The
    e-mail is sent once the surrounding transaction commits, so a rolled-back
    creation never mails a dead link.
    """
    return _issue(
        _normalize(email),
        role,
        invited_by=None,
        inviter=inviter,
        origin=origin,
        workspace=workspace,
        full_name=full_name,
        on_commit=True,
    )


def revoke(pk: Any) -> None:
    """Revoke a pending invitation (soft delete)."""
    invitation = pending().filter(pk=pk).first()
    if invitation is None or not close(invitation, "revoked"):
        raise NotFound(_("Invitation not found."))
