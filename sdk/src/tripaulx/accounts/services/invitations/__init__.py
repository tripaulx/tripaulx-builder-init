"""Invitations: create, list, revoke and accept.

- :mod:`.issue`: create (by a member or by the platform), list, revoke and
  e-mail them; :mod:`.resend`: e-mail a pending one again;
- :mod:`.accept`: create the invited user, from the link's token (link mode)
  or after the central login proved the e-mail (informative mode);
- :mod:`.modes`: ``INVITATION_MODE``, the entry page and the fields asked on
  first access.
"""

from .accept import CENTRAL_VIA, accept, accept_proven
from .issue import (
    close,
    create,
    create_for_platform,
    hash_token,
    is_member,
    pending,
    revoke,
)
from .modes import INFORMATIVE, LINK, field_names, informative, mode
from .resend import resend

__all__ = [
    "CENTRAL_VIA",
    "INFORMATIVE",
    "LINK",
    "accept",
    "accept_proven",
    "close",
    "create",
    "create_for_platform",
    "field_names",
    "hash_token",
    "informative",
    "is_member",
    "mode",
    "pending",
    "resend",
    "revoke",
]
