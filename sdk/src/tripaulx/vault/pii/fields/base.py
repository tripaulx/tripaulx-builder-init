"""``PersonalTextField``: a text column stored encrypted, read in clear.

The value is encrypted on save and decrypted on read, with the key of the
scope (see :mod:`..scope`), bound to the field's table and column: a
ciphertext copied to another column does not decrypt. The model attribute
always holds the clear value, so saving always encrypts it, even when it
looks like a ciphertext. Renaming the table or the column of a personal field
therefore needs its values decrypted and encrypted again.

Lookups: with ``index="<blind index field>"``, ``exact``, ``iexact`` and
``in`` compare on the index column (so ``get_by_natural_key``,
``authenticate`` and ``validate_unique`` keep working). ``isnull`` works as
usual. Any other lookup raises ``FieldError``: it fails loudly, never with
silently empty results.
"""

from __future__ import annotations

from typing import Any

from django.core import validators
from django.core.exceptions import FieldError
from django.db import models
from django.utils.translation import gettext_lazy as _

from .. import crypto, normalize
from ..scope import AUTO, check

PATH = "tripaulx.vault.pii.fields"


class PersonalTextField(models.TextField):
    """Text encrypted at rest, optionally searchable through a blind index.

    Args:
        index: name of the :class:`BlindIndexField` that indexes this value.
        scope: ``"auto"`` (workspace key in a workspace, platform key in
            public) or ``"platform"`` (always the platform key).
        normalize: purpose whose rule rewrites the stored value on save
            (e.g. ``"tax_id"`` keeps digits only); ``None`` stores it as is.
    """

    description = _("Personal text (encrypted)")

    def __init__(
        self,
        *args: Any,
        index: str | None = None,
        scope: str = AUTO,
        normalize: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Store the options; ``max_length`` is validated on the clear value."""
        self.index_field_name = index
        self.scope = check(scope)
        self.normalize = normalize
        super().__init__(*args, **kwargs)
        if self.max_length is not None:
            self.validators.append(validators.MaxLengthValidator(self.max_length))

    def deconstruct(self) -> tuple[str, str, list[Any], dict[str, Any]]:
        """Keep the options and a short, stable import path in migrations."""
        name, _path, args, kwargs = super().deconstruct()
        if self.index_field_name:
            kwargs["index"] = self.index_field_name
        if self.scope != AUTO:
            kwargs["scope"] = self.scope
        if self.normalize:
            kwargs["normalize"] = self.normalize
        return name, f"{PATH}.{type(self).__name__}", args, kwargs

    @property
    def location(self) -> str:
        """Return the context bound into the ciphertexts: table and column."""
        return crypto.location(self.model._meta.db_table, self.column)

    def seal(self, text: str, connection: Any) -> str:
        """Encrypt ``text`` (clear, never passed through) for this column."""
        return crypto.encrypt(text, self.scope, connection, context=self.location)

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        """Decrypt what the database returns (a legacy clear value passes)."""
        if value is None:
            return value
        return crypto.decrypt(value, self.scope, connection, context=self.location)

    def get_db_prep_value(
        self, value: Any, connection: Any, prepared: bool = False
    ) -> Any:
        """Encrypt with the key of the connection's scope before writing."""
        value = super().get_db_prep_value(value, connection, prepared)
        if value is None or value == "":
            return value
        return self.seal(str(value), connection)

    def pre_save(self, model_instance: Any, add: bool) -> Any:
        """Apply the ``normalize`` rule to the attribute before it is saved."""
        value = super().pre_save(model_instance, add)
        if self.normalize and isinstance(value, str):
            value = normalize.for_purpose(self.normalize, value)
            setattr(model_instance, self.attname, value)
        return value

    def get_lookup(self, lookup_name: str) -> Any:
        """Return the indexed lookup, ``isnull``, or raise ``FieldError``."""
        if lookup_name == "isnull":
            return super().get_lookup(lookup_name)
        from ..lookups import PERSONAL_LOOKUPS

        found = PERSONAL_LOOKUPS.get(lookup_name)
        if found is None:
            raise FieldError(
                f"{self.model.__name__}.{self.name} is encrypted: only exact, "
                f"iexact and in (through its blind index) and isnull are "
                f"supported, not {lookup_name!r}."
            )
        return found

    def get_transform(self, lookup_name: str) -> Any:
        """No transform applies to a ciphertext."""
        return None

    def formfield(self, **kwargs: Any) -> Any:
        """Return a one-line input when ``max_length`` is set, else a text area."""
        if self.max_length is None:
            return super().formfield(**kwargs)
        return models.Field.formfield(self, **{"max_length": self.max_length, **kwargs})


class PersonalEmailField(PersonalTextField):
    """An e-mail address encrypted at rest (validated and shown as e-mail)."""

    default_validators = [validators.validate_email]
    description = _("Personal e-mail address (encrypted)")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Default ``max_length`` to 254, like Django's ``EmailField``."""
        kwargs.setdefault("max_length", 254)
        super().__init__(*args, **kwargs)

    def formfield(self, **kwargs: Any) -> Any:
        """Return an e-mail input, not a text area."""
        from django import forms

        return super().formfield(**{"form_class": forms.EmailField, **kwargs})
