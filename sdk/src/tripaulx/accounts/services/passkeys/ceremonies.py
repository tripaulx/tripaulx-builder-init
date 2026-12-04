"""Registration and authentication ceremonies (py_webauthn wrappers)."""

from __future__ import annotations

import json
import secrets
from typing import Any

from django.db import connection
from django.http import HttpRequest
from django.utils.translation import gettext as _
from webauthn import (
    base64url_to_bytes,
    generate_registration_options,
    options_to_json,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    ResidentKeyRequirement,
)

from ...models import WebAuthnCredential
from ..errors import PasskeyError
from . import assertions, handles
from . import relying_party as rp


def _registration_key(user: Any) -> str:
    """Cache key of a registration challenge: schema and pk (pks repeat)."""
    return f"{rp.REGISTRATION_PREFIX}{connection.schema_name}:{user.pk}"


def registration_options(user: Any, request: HttpRequest) -> dict[str, Any]:
    """Return registration options and remember the challenge for ``user``."""
    options = generate_registration_options(
        rp_id=rp.rp_id_for(request),
        rp_name=rp.rp_name(),
        user_id=handles.user_id_bytes(user),
        user_name=user.email,
        user_display_name=user.get_full_name() or user.email,
        exclude_credentials=assertions.descriptors(user.passkeys.all()),
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=rp.user_verification(),
        ),
    )
    rp.store_challenge(_registration_key(user), bytes_to_base64url(options.challenge))
    return json.loads(options_to_json(options))


def verify_registration(
    user: Any, credential: str, name: str, *, request: HttpRequest
) -> WebAuthnCredential:
    """Verify the browser's registration response and store the passkey."""
    challenge = rp.pop_challenge(_registration_key(user))
    if not challenge:
        raise PasskeyError(_("The challenge expired. Try again."))
    origins = rp.expected_origins_for(request)
    if not origins:  # a native app of a project without MOBILE_APPS
        raise PasskeyError(_("Passkeys are not available in this app."))
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp.rp_id_for(request),
            expected_origin=origins,
            require_user_verification=rp.uv_required(),
        )
    except Exception as exc:  # noqa: BLE001 - any library failure is a refusal
        raise PasskeyError(_("Could not register the passkey.")) from exc
    return WebAuthnCredential.objects.create(
        user=user,
        credential_id=bytes_to_base64url(verified.credential_id),
        public_key=bytes_to_base64url(verified.credential_public_key),
        sign_count=verified.sign_count,
        aaguid=str(verified.aaguid or ""),
        name=(name or "Passkey")[:120],
    )


def authentication_options(
    user: Any = None, *, request: HttpRequest
) -> tuple[str, dict[str, Any]]:
    """Return ``(ticket, options)``; without ``user``, any passkey may answer.

    The ticket links "begin" to "complete" through the cache.
    """
    credentials = user.passkeys.all() if user is not None else None
    challenge, options = assertions.assertion_options(
        credentials, rp_id=rp.rp_id_for(request)
    )
    ticket = secrets.token_urlsafe(24)
    rp.store_challenge(f"{rp.AUTHENTICATION_PREFIX}{ticket}", challenge)
    return ticket, options


def verify_authentication(
    ticket: str, credential: str, *, request: HttpRequest
) -> WebAuthnCredential:
    """Verify an authentication response; update and return the credential."""
    challenge = rp.pop_challenge(f"{rp.AUTHENTICATION_PREFIX}{ticket}")
    if not challenge:
        raise PasskeyError(_("The challenge expired. Try again."))
    return assertions.check_assertion(
        credential,
        challenge=challenge,
        rp_id=rp.rp_id_for(request),
        origins=rp.expected_origins_for(request),
    )
