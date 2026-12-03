"""Keep the seats in step with the member's own account in the partner.

Two things follow the member without anyone asking:

- a new password: every seat gets the new record and its sessions end, so the
  old password stops working everywhere at once;
- deactivation: every seat is revoked. Reactivating the member does not bring
  them back; a seat is granted again by someone who may grant it.

Both receivers do nothing outside a partner workspace.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django_tenants.utils import schema_context

from tripaulx.accounts.services import passwords

from . import scope, seats


def push_password(partner: Any, member: Any) -> int:
    """Copy the member's password record to their seats; return how many."""
    count = 0
    for seat in seats.of_member(partner, member):
        with schema_context(seat.client.workspace.schema_name):
            user = get_user_model().objects.filter(pk=seat.user_id).first()
            if user is None:
                continue
            user.password = member.password
            user.save(update_fields=["password"])
            passwords.end_sessions(user, "password_changed")
            count += 1
    return count


def revoke_all(partner: Any, member: Any, actor: Any) -> int:
    """Revoke every seat of ``member``; return how many."""
    held = list(seats.of_member(partner, member))
    for seat in held:
        seats.revoke(seat, actor=actor, force=True)
    return len(held)


def on_password_changed(sender: Any, user: Any, **kwargs: Any) -> None:
    """Receiver of ``tripaulx.accounts.signals.password_changed``."""
    partner = scope.current_partner()
    if partner is not None:
        push_password(partner, user)


def on_member_deactivated(sender: Any, user: Any, actor: Any, **kwargs: Any) -> None:
    """Receiver of ``tripaulx.accounts.signals.member_deactivated``."""
    partner = scope.current_partner()
    if partner is not None:
        revoke_all(partner, user, actor)
