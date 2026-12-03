"""Reading a refresh token a client presents.

The blacklist check of SimpleJWT is left to each path: a token from before
sessions may still be inside its adoption grace window after it was
blacklisted (see :mod:`.legacy`).
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import (
    ExpiredTokenError,
    InvalidToken,
    TokenError,
)
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ..errors import SessionExpired
from ..tokens import TenantRefreshToken

BLACKLIST_APP = "rest_framework_simplejwt.token_blacklist"
EXPIRED = _("Your session expired. Sign in again.")
ENDED = _("This session ended. Sign in again.")


class PresentedToken(TenantRefreshToken):
    """A refresh token decoded without the blacklist check."""

    def check_blacklist(self) -> None:
        """Skip: the caller decides when the blacklist matters."""


def decode(raw: str) -> PresentedToken:
    """Decode ``raw``: signature, type, ``exp`` and the schema claim.

    An expired token raises :class:`SessionExpired`; anything else that is
    wrong raises SimpleJWT's ``InvalidToken`` (``token_not_valid``).
    """
    try:
        return PresentedToken(raw)
    except ExpiredTokenError as exc:
        raise SessionExpired(EXPIRED) from exc
    except TokenError as exc:
        raise InvalidToken() from exc


def is_blacklisted(token: Any) -> bool:
    """Whether SimpleJWT blacklisted ``token`` (a rotation before sessions)."""
    if not apps.is_installed(BLACKLIST_APP):
        return False
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

    jti = token.get(jwt_settings.JTI_CLAIM)
    return BlacklistedToken.objects.filter(token__jti=jti).exists()


def user_of(token: Any) -> Any:
    """Return the user the token names, if allowed to authenticate; or None."""
    value = token.get(jwt_settings.USER_ID_CLAIM)
    field = jwt_settings.USER_ID_FIELD
    user = get_user_model().objects.filter(**{field: value}).first()
    if user is None or not jwt_settings.USER_AUTHENTICATION_RULE(user):
        return None
    return user
