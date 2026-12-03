"""Resend a pending invitation: a fresh e-mail and a new validity.

The invitation keeps its address, role, name and author. In link mode the old
link stops working (the token is rotated: only its hash is stored, so the raw
one cannot be mailed again); in informative mode no token is ever sent.
"""

from __future__ import annotations

from datetime import timedelta
import secrets
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from ...conf import app_settings
from ...models import Invitation, Role
from ...signals import invitation_issued
from ..errors import MembershipError, MembershipForbidden, NotFound
from .issue import hash_token, is_member, mail, pending


def resend(actor: Any, pk: Any, *, origin: str, workspace: str) -> Invitation:
    """E-mail the pending invitation ``pk`` again and restart its validity.

    ``actor`` is the member who resends; only an owner may resend an
    invitation for the owner role (as only an owner may create one).
    """
    invitation = pending().filter(pk=pk).first()
    if invitation is None:
        raise NotFound(_("Invitation not found."))
    if invitation.role == Role.OWNER and actor.role != Role.OWNER:
        raise MembershipForbidden(_("Only an owner can grant the owner role."))
    if is_member(invitation.email):
        raise MembershipError(_("This person is already a member."))
    token = secrets.token_urlsafe(32)
    ttl = int(app_settings.INVITATION_TTL_SECONDS)
    now = timezone.now()
    with transaction.atomic():
        renewed = Invitation.objects.filter(
            pk=invitation.pk, accepted_at__isnull=True, deleted_at__isnull=True
        ).update(
            token_hash=hash_token(token),
            expires_at=now + timedelta(seconds=ttl),
            updated_at=now,
        )
        if not renewed:
            raise NotFound(_("Invitation not found."))
        invitation.refresh_from_db()
        invitation_issued.send(sender=Invitation, invitation=invitation)
    mail(
        invitation,
        token,
        origin=origin,
        inviter=getattr(actor, "email", ""),
        workspace=workspace,
        days=max(1, ttl // 86400),
    )
    return invitation
