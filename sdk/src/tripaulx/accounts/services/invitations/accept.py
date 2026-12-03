"""Accept an invitation: create the invited user, once.

- :func:`accept` (link mode): the raw token of the e-mailed link is the proof
  of the mailbox. Refused in informative mode, whatever the token.
- :func:`accept_proven` (informative mode): the caller already proved the
  mailbox with a code of its own (the central login) and found the
  invitation for that e-mail; the person types the name, the password and
  the fields of ``INVITATION_FIELDS``.

Either way the invitation is claimed atomically with the creation of the
user: two concurrent acceptances create one account.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from ...models import Invitation
from ...signals import email_proven, invitation_closed
from .. import identity
from ..errors import (
    InvitationLinkDisabled,
    MembershipError,
    SignupError,
    ValueTaken,
)
from . import modes
from .issue import hash_token, is_member

#: ``via`` of ``email_proven`` for an invitation accepted after a central code.
CENTRAL_VIA = "central_invitation"


def _gone() -> MembershipError:
    return MembershipError(_("This invitation is invalid or has expired."))


def _names(profile: dict[str, str], fallback: str = "") -> tuple[str, str]:
    """First and last name from ``full_name``, the separate fields or ``fallback``.

    ``fallback`` is the name given by whoever invited; the invitee's own wins.
    """
    if profile.get("full_name"):
        return identity.split_full_name(profile["full_name"])
    first = (profile.get("first_name") or "").strip()
    if not first and fallback:
        return identity.split_full_name(fallback)
    return first[:150], (profile.get("last_name") or "").strip()[:150]


def _conflict(values: dict[str, Any]) -> Exception:
    """Explain a unique clash found by the database at creation time.

    A unique personal field (the tax id) taken in the meantime gets the
    answer registration gives; anything else is the e-mail taken by a
    concurrent acceptance.
    """
    manager = get_user_model()._default_manager
    for name, value in values.items():
        field = get_user_model()._meta.get_field(name)
        if getattr(field, "index_field_name", None) and manager.value_taken(
            name, value
        ):
            return ValueTaken(_("This value is already in use."), field=name)
    return _gone()


def _join(
    invitation: Invitation,
    password: str,
    names: tuple[str, str],
    values: dict[str, Any],
    via: str,
) -> Any:
    """Claim ``invitation`` and create its user in one transaction."""
    now = timezone.now()
    try:
        with transaction.atomic():
            claimed = Invitation.objects.filter(
                pk=invitation.pk, accepted_at__isnull=True, expires_at__gt=now
            ).update(accepted_at=now)
            if not claimed:
                raise _gone()
            user = get_user_model().objects.create_user(
                email=invitation.email,
                password=password,
                role=invitation.role,
                email_verified=True,
                first_name=names[0],
                last_name=names[1],
                **values,
            )
            invitation_closed.send(
                sender=Invitation, invitation=invitation, reason="accepted"
            )
            email_proven.send(sender=type(user), user=user, via=via)
    except IntegrityError as exc:
        raise _conflict(values) from exc
    return user


def accept(
    token: str, password: str, confirmation: str | None = None, **profile: str
) -> Any:
    """Create the invited user from the token of the e-mailed link.

    ``profile`` may hold ``full_name`` or ``first_name``/``last_name``;
    ``confirmation`` (the retyped password) is checked when given.

    Raises:
        InvitationLinkDisabled: invitations are informative.
    """
    if modes.informative():
        raise InvitationLinkDisabled(
            _("Invitations are accepted from the sign-in page.")
        )
    invitation = Invitation.objects.filter(token_hash=hash_token(token)).first()
    if invitation is None or not invitation.is_pending:
        raise _gone()
    if is_member(invitation.email):
        raise MembershipError(_("This person is already a member."))
    names = _names(profile, invitation.full_name)
    identity.check_new_password(
        password,
        password if confirmation is None else confirmation,
        identity.candidate_user(invitation.email, *names),
    )
    # The token only exists in the e-mail sent to that address.
    return _join(invitation, password, names, {}, "invitation")


def accept_proven(
    invitation: Invitation,
    password: str,
    confirmation: str,
    *,
    full_name: str,
    extra: dict[str, Any],
    via: str = CENTRAL_VIA,
) -> Any:
    """Create the invited user for a person who already proved the e-mail.

    The caller vouches that the person proved the mailbox of
    ``invitation.email`` (``via`` names how). ``full_name`` is required;
    ``extra`` is read for the fields of ``INVITATION_FIELDS`` only, so a
    protected field (the role, staff flags) is never written from it.

    Raises:
        MembershipError: the invitation is no longer pending.
        SignupError, PasswordError: an input must be fixed (``field``).
    """
    if not invitation.is_pending:
        raise _gone()
    if is_member(invitation.email):
        raise MembershipError(_("This person is already a member."))
    names = identity.split_full_name(full_name)
    if not names[0]:
        raise SignupError(_("Enter your full name."), field="full_name")
    identity.check_new_password(
        password, confirmation, identity.candidate_user(invitation.email, *names)
    )
    values = modes.clean_fields(extra)
    return _join(invitation, password, names, values, via)
