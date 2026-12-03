"""Issue and redeem the entry pass (see :class:`~..models.EntryPass`).

Redemption rules, all mandatory and in this order:

1. the pass is burned before any other check (single use even when the rest
   fails);
2. the pass is for THIS workspace: ``target_schema`` equals the schema the
   request was routed to and the schema of the connection;
3. the pass is for THIS client: a web pass on a web route, a native pass on
   a native route of the installation that asked for it (see
   :mod:`.installations`); and a pass bound to a browser comes with that
   browser's nonce cookie (see :mod:`.pass_binding`);
4. the account exists IN THIS schema with the same id AND the same e-mail, and
   is active;
5. the account's current e-mail is proven in this workspace;
6. the way in that unlocked it is still open: a password pass needs an
   account that may sign in with a password (not passkey-only); a passkey
   pass needs the account to still hold that passkey.

A pass of kind ``staff`` follows its own rules after 1 to 3: whoever asked
is still platform staff, and the account is the active support account of
this workspace (see :mod:`.support`).

Nothing here reads an id of another schema or a destination from the request.
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib.auth import get_user_model
from django.db import connection
from django.http import HttpRequest
from django_tenants.utils import get_public_schema_name

from tripaulx.accounts.services import passkeys
from tripaulx.vault.pii.network import client_ip

from ..conf import app_settings
from ..models import EntryPass
from . import installations, pass_binding, proofs, support
from .emails import email_index, matches, normalize_email
from .errors import PassRefused

logger = logging.getLogger(__name__)


def issue(
    request: HttpRequest,
    *,
    schema: str,
    user: Any,
    method: str = EntryPass.Method.PASSWORD,
    credential_id: str = "",
    bind_hash: str = "",
) -> str:
    """Mint a pass for ``user`` (an account of ``schema``); return the raw token.

    ``method`` says how the workspace was unlocked; a passkey pass also
    carries the ``credential_id`` of that passkey. ``bind_hash`` ties it to
    one browser (see :mod:`.pass_binding`).
    """
    EntryPass.purge_expired()
    return EntryPass.mint(
        ttl=app_settings.CENTRAL_PASS_TTL_SECONDS,
        target_schema=schema,
        user_id=str(user.pk),
        email_index=email_index(user.email),
        method=method,
        credential_id=credential_id,
        bind_hash=bind_hash,
        issued_ip=client_ip(request),
        **installations.fields(request),
    )


def _here(request: HttpRequest) -> str:
    """Return the workspace schema of this request, or refuse."""
    here = connection.schema_name
    routed = getattr(getattr(request, "tenant", None), "schema_name", None)
    if here == get_public_schema_name() or routed != here:
        raise PassRefused("not_a_workspace")
    return str(here)


def _staff_account(entry: EntryPass) -> Any:
    """Check a staff pass again and return the support account."""
    if not support.enabled() or not support.still_staff(entry.actor_email):
        raise PassRefused("actor_not_staff")
    user = get_user_model().objects.filter(pk=entry.user_id).first()
    if user is None or not user.is_active:
        raise PassRefused("support_account_off")
    if normalize_email(user.email) != support.support_email():
        raise PassRefused("not_the_support_account")
    return user


def redeem(request: HttpRequest, raw: str) -> tuple[Any, EntryPass]:
    """Burn the pass; return the local account and the pass, or refuse.

    The kind comes from the stored pass, never from the request.
    """
    entry = EntryPass.consume(raw)
    if entry is None:
        raise PassRefused("invalid_or_used")
    here = _here(request)
    if entry.target_schema != here:
        raise PassRefused("wrong_workspace")
    if not installations.matches(request, entry):
        raise PassRefused("wrong_client")
    if not pass_binding.matches(request, entry.bind_hash):
        raise PassRefused("unbound")
    if entry.kind == EntryPass.Kind.STAFF:
        return _staff_account(entry), entry
    if entry.kind != EntryPass.Kind.MEMBER:
        raise PassRefused("unknown_kind")
    return _member_account(entry, here), entry


def _member_account(entry: EntryPass, here: str) -> Any:
    """Check a member pass again and return the person's own account."""
    user = get_user_model().objects.filter(pk=entry.user_id).first()
    if user is None or not user.is_active:
        raise PassRefused("account_missing_or_inactive")
    if not matches(entry.email_index, user.email):
        raise PassRefused("email_mismatch")
    if not proofs.is_proven(user, here):
        raise PassRefused("email_not_proven")
    if entry.method == EntryPass.Method.PASSKEY:
        if not user.passkeys.filter(credential_id=entry.credential_id).exists():
            raise PassRefused("passkey_removed")
    elif entry.method != EntryPass.Method.PASSWORD:
        raise PassRefused("unknown_method")
    elif not user.has_usable_password() or passkeys.password_login_blocked(user):
        raise PassRefused("password_login_closed")
    return user


def log_refusal(refused: PassRefused) -> None:
    """Write the reason of a refused pass to the log (never to the response)."""
    logger.warning(
        "central: entry pass refused reason=%s schema=%s",
        refused.reason,
        connection.schema_name,
    )
