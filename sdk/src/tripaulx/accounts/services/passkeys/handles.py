"""The WebAuthn user handle of an account (see :class:`~...models.PasskeyHandle`).

Registration puts :func:`handle_for` in ``user.id``: 32 random bytes, so two
accounts with the same primary key in two workspaces are two people to an
authenticator. An assertion's ``userHandle``, when the browser sends one, must
be that handle or the legacy ``str(pk)`` of passkeys registered before it
(:func:`matches`); anything else is refused.
"""

from __future__ import annotations

import hmac
import secrets
from typing import Any

from django.db import IntegrityError, transaction
from webauthn import base64url_to_bytes
from webauthn.helpers import bytes_to_base64url

from ...models import PasskeyHandle


def new_handle() -> str:
    """Return a fresh handle: base64url of 32 random bytes."""
    return bytes_to_base64url(secrets.token_bytes(32))


def _stored(user: Any) -> str | None:
    """Return the handle of ``user`` already stored, if any."""
    found = PasskeyHandle.all_objects.filter(user=user).values_list("handle")
    row = found.first()
    return str(row[0]) if row else None


def handle_for(user: Any) -> str:
    """Return the handle of ``user``, creating it on first use.

    Two concurrent first registrations agree on one handle: the loser of the
    unique constraint reads the winner's.
    """
    existing = _stored(user)
    if existing is not None:
        return existing
    try:
        with transaction.atomic():
            return str(
                PasskeyHandle.objects.create(user=user, handle=new_handle()).handle
            )
    except IntegrityError:
        return str(_stored(user))


def user_id_bytes(user: Any) -> bytes:
    """Return the ``user.id`` bytes of a new registration."""
    return base64url_to_bytes(handle_for(user))


def _decode(raw: str) -> bytes | None:
    """Decode a base64url ``userHandle``; ``None`` if it is malformed."""
    try:
        return base64url_to_bytes(raw)
    except (ValueError, TypeError):
        return None


def matches(user: Any, raw: str) -> bool:
    """Whether ``raw`` (base64url) is the handle of ``user``, new or legacy.

    Compared in constant time.
    """
    given = _decode(raw)
    if given is None:
        return False
    accepted = [str(user.pk).encode()]
    stored = _stored(user)
    if stored is not None:
        accepted.append(base64url_to_bytes(stored))
    found = False
    for candidate in accepted:
        found |= hmac.compare_digest(given, candidate)
    return found
