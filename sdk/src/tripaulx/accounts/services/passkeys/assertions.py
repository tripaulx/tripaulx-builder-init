"""Passkey assertions with an explicit relying party (py_webauthn wrappers).

The workspace login (:mod:`.ceremonies`) and the central login both verify
assertions through these two functions. The caller decides the RP ID, the
accepted origins and where the challenge is kept; nothing here reads the
request. Run them inside the schema of the account: credentials live there.
"""

from __future__ import annotations

from collections.abc import Iterable
import json
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    options_to_json,
    verify_authentication_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import PublicKeyCredentialDescriptor

from ...models import WebAuthnCredential
from ..errors import PasskeyError
from . import handles
from .relying_party import user_verification, uv_required


def descriptors(
    credentials: Iterable[WebAuthnCredential],
) -> list[PublicKeyCredentialDescriptor]:
    """Return ``credentials`` as WebAuthn descriptors (to exclude or allow)."""
    return [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(cred.credential_id))
        for cred in credentials
    ]


def assertion_options(
    credentials: Iterable[WebAuthnCredential] | None, *, rp_id: str
) -> tuple[str, dict[str, Any]]:
    """Return ``(challenge, options)``; the caller stores the challenge.

    Without ``credentials`` any passkey of the RP may answer.
    """
    allowed = descriptors(credentials) if credentials is not None else []
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=allowed or None,
        user_verification=user_verification(),
    )
    challenge = bytes_to_base64url(options.challenge)
    return challenge, json.loads(options_to_json(options))


def _parsed(credential: str) -> tuple[str, str]:
    """Return the credential id and the ``userHandle`` (``""`` when absent)."""
    try:
        data = json.loads(credential)
        raw_id = str(data["id"])
        response = data.get("response") or {}
        user_handle = response.get("userHandle") or ""
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PasskeyError(_("Invalid credential.")) from exc
    return raw_id, str(user_handle)


def _stored(raw_id: str, owners: Iterable[Any] | None) -> WebAuthnCredential:
    """Return the credential the assertion names, among ``owners`` if given."""
    found = WebAuthnCredential.objects.filter(credential_id=raw_id)
    if owners is not None:
        found = found.filter(user__in=[owner.pk for owner in owners])
    stored = found.select_related("user").first()
    if stored is None:
        raise PasskeyError(_("Passkey not recognized."))
    return stored


def check_assertion(
    credential: str,
    *,
    challenge: str,
    rp_id: str,
    origins: list[str],
    owners: Iterable[Any] | None = None,
) -> WebAuthnCredential:
    """Verify an assertion; update and return the credential that signed it.

    ``owners`` limits the credentials looked up to those accounts. A
    ``userHandle`` in the answer must belong to the credential's account (new
    or legacy handle): py_webauthn does not check it. Any failure raises
    :class:`PasskeyError`.
    """
    if not origins:  # a native app of a project without MOBILE_APPS
        raise PasskeyError(_("Passkeys are not available in this app."))
    raw_id, user_handle = _parsed(credential)
    stored = _stored(raw_id, owners)
    if user_handle and not handles.matches(stored.user, user_handle):
        raise PasskeyError(_("Passkey authentication failed."))
    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origins,
            credential_public_key=base64url_to_bytes(stored.public_key),
            credential_current_sign_count=stored.sign_count,
            require_user_verification=uv_required(),
        )
    except Exception as exc:  # noqa: BLE001 - any library failure is a refusal
        raise PasskeyError(_("Passkey authentication failed.")) from exc
    stored.sign_count = verified.new_sign_count
    stored.last_used_at = timezone.now()
    stored.save(update_fields=["sign_count", "last_used_at", "updated_at"])
    return stored
