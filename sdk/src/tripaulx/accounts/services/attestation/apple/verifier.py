"""``AppAttestVerifier``: App Attest keys of this schema and their assertions.

A key is registered once at ``attest/key/`` (:meth:`register`), which checks
Apple's attestation and stores it as an :class:`AttestedKey` of the app
installation. Each sign-in then carries an assertion (:meth:`verify`), and so
does each refresh of a session bound to the key (:func:`assert_key`).
"""

from __future__ import annotations

import base64
import binascii
import hashlib

from django.db import IntegrityError, transaction
from django.utils import timezone

from tripaulx.core import mobile

from ....conf import app_settings
from ....models import AttestedKey
from ...sessions.client import ClientInfo
from ..evidence import Evidence, b64decode
from ..verifiers import Verdict
from . import checks
from .errors import AppAttestError


def _key_id(value: str) -> bytes:
    """Decode a key id (base64 of 32 bytes, as DCAppAttestService gives it)."""
    try:
        raw = b64decode(value)
    except (ValueError, binascii.Error) as exc:
        raise AppAttestError("malformed key id") from exc
    if len(raw) != 32:
        raise AppAttestError("malformed key id")
    return raw


def _stored_id(raw: bytes) -> str:
    """Return the key id as it is stored (base64url, no padding)."""
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _client_data_hash(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def register(key_id: str, attestation: str, challenge: str, client: ClientInfo) -> str:
    """Check an attestation of ``key_id`` and store the key; return its id.

    Raises :class:`AppAttestError`. The same key again, for the same
    installation, is accepted (the app retried); for another one, refused.
    """
    raw_id = _key_id(key_id)
    try:
        attested = checks.attestation(
            b64decode(attestation),
            key_id=raw_id,
            client_data_hash=_client_data_hash(challenge.encode()),
            app_ids=mobile.ios_app_ids(),
            environment=str(app_settings.APP_ATTEST_ENVIRONMENT),
        )
    except (ValueError, binascii.Error) as exc:
        raise AppAttestError("malformed attestation") from exc
    stored_id = _stored_id(raw_id)
    public_key = base64.urlsafe_b64encode(attested.public_key).decode().rstrip("=")
    try:
        with transaction.atomic():
            AttestedKey.objects.create(
                key_id=stored_id,
                app_id=attested.app_id,
                public_key=public_key,
                installation=client.installation,
            )
    except IntegrityError:
        found = AttestedKey.objects.filter(key_id=stored_id).first()
        if found is None or not client.owns(found.installation):
            raise AppAttestError("key registered by another installation") from None
    return stored_id


def assert_key(key_id: str, assertion: str, data: bytes, client: ClientInfo) -> str:
    """Check an assertion over ``data`` by a key of ``client``; return its id.

    The key row is locked and its counter raised (a replay fails).
    """
    stored_id = _stored_id(_key_id(key_id))
    with transaction.atomic():
        key = AttestedKey.objects.select_for_update().filter(key_id=stored_id).first()
        if key is None or not client.owns(key.installation):
            raise AppAttestError("unknown key")
        try:
            key.counter = checks.assertion(
                b64decode(assertion),
                public_key=b64decode(key.public_key),
                client_data_hash=_client_data_hash(data),
                app_id=key.app_id,
                previous=key.counter,
            )
        except (ValueError, binascii.Error) as exc:
            raise AppAttestError("malformed assertion") from exc
        key.last_used_at = timezone.now()
        key.save(update_fields=["counter", "last_used_at", "updated_at"])
    return stored_id


class AppAttestVerifier:
    """The iOS verifier of a sign-in: an assertion over the challenge."""

    def verify(self, evidence: Evidence, *, client: ClientInfo) -> Verdict:
        """Check the assertion; the verdict names the key it proved."""
        if not evidence.key_id or not evidence.assertion:
            return Verdict(False, "missing_assertion")
        try:
            key_id = assert_key(
                evidence.key_id, evidence.assertion, evidence.challenge.encode(), client
            )
        except AppAttestError as exc:
            return Verdict(False, str(exc))
        return Verdict(True, key_id=key_id)
