"""JWTs (SimpleJWT) bound to the workspace schema that issued them.

One ``SECRET_KEY`` signs the tokens of the whole deploy, and ``user_id`` is
the sequential primary key of the users table **of each schema**: id 1 exists
in every workspace. Without anything else in the payload, a token issued by
``a.example.com`` would authenticate as a different person on
``b.example.com``. The defence is a ``schema`` claim stamped at issue time and
checked on every use. A token without the claim is refused too: its absence
never counts as permission.

Every token also belongs to a session (``sid``, and ``gen`` for the refresh
generation): see :mod:`tripaulx.accounts.services.sessions`. The helpers here
open one.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken, Token

#: Claim holding the schema the token was issued in. SimpleJWT copies refresh
#: claims into the access token, so stamping the refresh covers the pair.
CLAIM_SCHEMA = "schema"
#: Claim holding the id of the session (``AuthSession``) the token belongs to.
CLAIM_SID = "sid"
#: Claim holding the generation of the refresh token (see ``sessions``).
CLAIM_GEN = "gen"

#: Deliberately vague: a token from another workspace gets no confirmation
#: that it is valid somewhere else.
WRONG_SCHEMA = _("Token not valid for this workspace. Log in again.")


def check_schema(token: Token) -> None:
    """Refuse a token whose schema claim is not the current schema."""
    if token.get(CLAIM_SCHEMA) != connection.schema_name:
        raise InvalidToken({"detail": str(WRONG_SCHEMA)})


class TenantRefreshToken(RefreshToken):
    """Refresh token that refuses to be *read* outside its own schema.

    The check lives in ``__init__`` because a refresh token enters through
    paths that skip authentication (refresh and logout). Creating a new token
    (``token=None``) has nothing to check; :func:`refresh_for` stamps it.
    """

    def __init__(self, token: Any = None, verify: bool = True) -> None:
        """Decode the token and check its schema claim."""
        super().__init__(token, verify=verify)
        if token is not None and verify:
            check_schema(self)


def refresh_for(user: Any, request: Any = None) -> RefreshToken:
    """Open a web session for ``user`` and return its refresh token.

    For code that signs someone in outside the login flows (tests, tools).
    The token carries the schema, the session and the generation claims, and
    its ``access_token`` property gives the matching access token.
    """
    from . import sessions

    session = sessions.open_session(user, request, "internal")
    return sessions.build_refresh(session)


def access_for(user: Any, request: Any = None, **claims: Any) -> Token:
    """Return an access token alone (no refresh), bound to this schema.

    It opens a session that ends with the token, so it cannot renew itself
    and can be revoked like any other. ``claims`` are added as is.
    """
    from . import sessions

    session = sessions.open_session(user, request, "internal", access_only=True)
    return sessions.build_access(session, **claims)


def tokens_for(user: Any, request: Any = None) -> dict[str, str]:
    """Open a web session and return its ``access``/``refresh`` pair."""
    from . import sessions

    return sessions.pair(sessions.open_session(user, request, "internal"))


def blacklist_all(user: Any) -> int:
    """End every session of ``user`` (and pre-session refresh tokens)."""
    from . import sessions

    return sessions.revoke_all(user, "revoked")
