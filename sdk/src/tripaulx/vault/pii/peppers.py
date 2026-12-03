"""The global index pepper of the environment (``PII_INDEX_PEPPER``).

It indexes personal data of the public schema, the only place where one
person is matched across workspaces. It never indexes workspace data (each
workspace has its own pepper in the vault).

This module imports no model, so settings may import
:func:`validate_index_pepper` (the template's ``prod.py`` does).
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Iterable
import hashlib
import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from ..conf import app_settings

PEPPER_SIZE = 32
ENV_NAME = "APP_PII_INDEX_PEPPER"
PREVIOUS_ENV_NAME = "APP_PII_PREVIOUS_INDEX_PEPPERS"


def generate_pepper() -> str:
    """Return a new random pepper, base64-encoded for the environment."""
    return base64.urlsafe_b64encode(os.urandom(PEPPER_SIZE)).decode()


def decode(raw: str) -> bytes:
    """Decode a configured pepper, refusing anything but 32 bytes of base64."""
    try:
        pepper = base64.urlsafe_b64decode(raw)
    except (binascii.Error, ValueError) as exc:
        raise ImproperlyConfigured(f"{ENV_NAME} is not valid base64.") from exc
    if len(pepper) != PEPPER_SIZE:
        raise ImproperlyConfigured(f"{ENV_NAME} must be 32 bytes long.")
    return pepper


def validate_index_pepper(raw: str | None, previous: Iterable[str] = ()) -> None:
    """Raise ``ImproperlyConfigured`` unless the peppers are usable.

    ``raw`` is the current pepper; ``previous`` the ones kept during a
    rotation (``APP_PII_PREVIOUS_INDEX_PEPPERS``). Each previous pepper must
    decode too and differ from the current one, so a typo stops the deploy
    instead of every lookup.
    """
    if not raw:
        raise ImproperlyConfigured(
            f"{ENV_NAME} is not set. Generate one with `manage.py generate_pii_pepper`."
        )
    current_pepper = decode(raw)
    for old in (item for item in previous if item):
        try:
            old_pepper = decode(old)
        except ImproperlyConfigured as exc:
            raise ImproperlyConfigured(
                f"An entry of {PREVIOUS_ENV_NAME} is not a valid pepper."
            ) from exc
        if old_pepper == current_pepper:
            raise ImproperlyConfigured(
                f"{PREVIOUS_ENV_NAME} repeats the current {ENV_NAME}."
            )


def current() -> bytes:
    """Return the pepper that writes new indexes.

    Without a configured value it derives one from ``SECRET_KEY``: fine for
    development, refused in production by :func:`validate_index_pepper`.
    """
    raw = app_settings.PII_INDEX_PEPPER
    if raw:
        return decode(raw)
    return hashlib.sha256(f"pii-index:{settings.SECRET_KEY}".encode()).digest()


def candidates() -> list[bytes]:
    """Return the current pepper followed by the previous ones (for lookups)."""
    return [
        current(),
        *(decode(raw) for raw in app_settings.PII_PREVIOUS_INDEX_PEPPERS if raw),
    ]
