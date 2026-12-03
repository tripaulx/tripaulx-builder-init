"""Record and read e-mail proofs (see :class:`~..models.EmailProof`).

A proof is only written when something that travelled by e-mail came back: a
code typed, an invitation accepted. Being registered with an address proves
nothing, since whoever manages a workspace can create an account with anyone's
e-mail.

Rows keep the global blind index of the address, never the address.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.utils import timezone
from django_tenants.utils import get_public_schema_name

from ..models import EmailProof
from .emails import email_index, matches


def record(user: Any, via: str) -> None:
    """Store that ``user`` of the current schema proved its current e-mail."""
    schema = connection.schema_name
    index = email_index(getattr(user, "email", ""))
    if schema == get_public_schema_name() or not index:
        return
    EmailProof.objects.update_or_create(
        workspace_schema=schema,
        user_id=str(user.pk),
        defaults={
            "email": "",
            "email_index": index,
            "via": via[:32],
            "verified_at": timezone.now(),
        },
    )


def is_proven(user: Any, schema: str) -> bool:
    """Whether the **current** e-mail of ``user`` was proven in ``schema``."""
    proof = EmailProof.objects.filter(
        workspace_schema=schema, user_id=str(user.pk)
    ).first()
    return proof is not None and matches(proof.email_index, getattr(user, "email", ""))


def on_email_proven(sender: Any, user: Any, via: str, **kwargs: Any) -> None:
    """Receiver of ``tripaulx.accounts.signals.email_proven``."""
    record(user, via)
