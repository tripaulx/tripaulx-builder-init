"""Accept an informative invitation from the central login.

The central session proved the e-mail with a code typed for it (a session a
trusted device opened answers ``code_required``: two factors, the inbox is
proven by a code, never by the device alone); the invitation was found
for that e-mail (:mod:`.invitation_directory`, checked again here). The person
types the full name, the password twice and the fields of
``INVITATION_FIELDS``. The account is created inside the workspace schema with
a verified e-mail and the invited role, the invitation is claimed in the same
transaction (a second acceptance or a revocation in between fails), the proof
of the e-mail is recorded (``email_proven``, ``via="central_invitation"``) and
the workspace is left unlocked in this central session, so the normal
``enter`` step issues the pass.

It shares the lockout of the password unlock: refused while locked, and a
workspace without an invitation for the e-mail counts as a failure, like a
workspace without an account does there, and so does a unique value (the tax
id) another account holds, so the answer cannot be used to probe who holds
one. Other input errors (a weak password, a missing field) do not count.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.utils.translation import gettext as _
from django_tenants.utils import schema_context

from tripaulx.accounts.services import invitations
from tripaulx.accounts.services.errors import MembershipError, ValueTaken

from ..models import CentralSession
from . import flow, invitation_directory, limits, unlock
from .errors import CentralError, CodeRequired


def _invalid() -> CentralError:
    return CentralError(
        _("This invitation is no longer valid."), code="invitation_invalid"
    )


def accept(
    session: CentralSession,
    workspace_id: Any,
    *,
    password: str,
    confirmation: str,
    full_name: str,
    extra: Mapping[str, Any],
) -> Any:
    """Create the invited account and unlock its workspace; return the user.

    Raises:
        CentralLocked: too many failed unlocks of this e-mail.
        CentralError: ``invitation_invalid`` (gone, not for this e-mail).
        SignupError, PasswordError: an input must be fixed (``field``).
    """
    if session.opened_by != CentralSession.OpenedBy.CODE:
        raise CodeRequired(
            _("Confirm your e-mail with a new code to accept this invitation.")
        )
    flow.ensure_not_locked(session)
    invited = invitation_directory.find(session.email_index, workspace_id)
    if invited is None:
        limits.register_password_failure(session.email_index)
        raise _invalid()
    with schema_context(invited.schema):
        try:
            user = invitations.accept_proven(
                invited.invitation,
                password,
                confirmation,
                full_name=full_name,
                extra=dict(extra),
            )
        except MembershipError as exc:
            raise _invalid() from exc
        except ValueTaken:
            # The answer stays registration's; counting it bounds the probing.
            limits.register_password_failure(session.email_index)
            raise
    unlock.remember(session, invited.schema, user)
    limits.clear_password_failures(session.email_index)
    return user
