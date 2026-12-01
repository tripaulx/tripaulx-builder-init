"""Model fields encrypted with the key of the current workspace.

Use them in apps installed in the workspace schemas. The value is encrypted
when saved and decrypted when read, with the key of the schema the
connection is on; the public schema has no workspace key and refuses both.

``EncryptedTextField`` cannot be filtered on. To look a value up, keep a
``CharField(max_length=64, db_index=True)`` next to it with
:func:`tripaulx.vault.services.blind_index` of the normalized value.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from .services import cipher


class EncryptedTextField(models.TextField):
    """A text column stored as a vault ciphertext of the current workspace."""

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        """Decrypt what the database returns."""
        if value is None:
            return value
        return cipher.decrypt(value)

    def get_prep_value(self, value: Any) -> Any:
        """Encrypt before writing (a value already encrypted is kept)."""
        value = super().get_prep_value(value)
        if value is None or value == "" or cipher.is_ciphertext(value):
            return value
        return cipher.encrypt(str(value))
