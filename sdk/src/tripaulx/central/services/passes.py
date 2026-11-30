"""Issue and redeem the entry pass (see :class:`~..models.EntryPass`).

Redemption rules, all mandatory and in this order:

1. the pass is burned before any other check (single use even when the rest
   fails);
2. the pass is for THIS workspace: ``target_schema`` equals the schema the
   request was routed to and the schema of the connection;
3. the account exists IN THIS schema with the same id AND the same e-mail, and
   is active;
4. the account's current e-mail is proven in this workspace;
5. the account may sign in with a password (not passkey-only).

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
from tripaulx.accounts.services.trusted_devices import client_ip

from ..conf import app_settings
from ..models import EntryPass
from . import proofs
from .emails import normalize_email
from .errors import PassRefused

logger = logging.getLogger(__name__)


def issue(request: HttpRequest, *, schema: str, user: Any) -> str:
    """Mint a pass for ``user`` (an account of ``schema``); return the raw token."""
    EntryPass.purge_expired()
    return EntryPass.mint(
        ttl=app_settings.CENTRAL_PASS_TTL_SECONDS,
        target_schema=schema,
        user_id=str(user.pk),
        email=normalize_email(user.email),
        issued_ip=client_ip(request),
    )


def _here(request: HttpRequest) -> str:
    """Return the workspace schema of this request, or refuse."""
    here = connection.schema_name
    routed = getattr(getattr(request, "tenant", None), "schema_name", None)
    if here == get_public_schema_name() or routed != here:
        raise PassRefused("not_a_workspace")
    return str(here)


def redeem(request: HttpRequest, raw: str) -> Any:
    """Burn the pass and return the local account; else :class:`PassRefused`."""
    entry = EntryPass.consume(raw)
    if entry is None:
        raise PassRefused("invalid_or_used")
    here = _here(request)
    if entry.target_schema != here:
        raise PassRefused("wrong_workspace")
    if entry.kind != EntryPass.Kind.MEMBER:
        raise PassRefused("unknown_kind")
    user = get_user_model().objects.filter(pk=entry.user_id).first()
    if user is None or not user.is_active:
        raise PassRefused("account_missing_or_inactive")
    if normalize_email(user.email) != entry.email:
        raise PassRefused("email_mismatch")
    if not proofs.is_proven(user, here):
        raise PassRefused("email_not_proven")
    if not user.has_usable_password() or passkeys.password_login_blocked(user):
        raise PassRefused("password_login_closed")
    return user


def log_refusal(refused: PassRefused) -> None:
    """Write the reason of a refused pass to the log (never to the response)."""
    logger.warning(
        "central: entry pass refused reason=%s schema=%s",
        refused.reason,
        connection.schema_name,
    )
