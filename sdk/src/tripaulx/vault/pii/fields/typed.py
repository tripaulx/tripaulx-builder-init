"""Personal values that are not plain text: dates and JSON, encrypted.

Both are stored as a vault ciphertext of their text form (ISO date, JSON)
and come back as Python values. They take no index: nobody looks a person up
by birth date, and JSON is searched by its own columns, never by content.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.utils.translation import gettext_lazy as _

from .base import PersonalTextField


class PersonalDateField(PersonalTextField):
    """A date (e.g. birth date) stored encrypted as ``YYYY-MM-DD``."""

    description = _("Personal date (encrypted)")
    default_error_messages = {
        "invalid_date": _("Enter a valid date (YYYY-MM-DD)."),
    }

    def to_python(self, value: Any) -> datetime.date | None:
        """Return a ``date``; ``None`` or ``""`` is no date."""
        if value is None or value == "":
            return None
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        try:
            return datetime.date.fromisoformat(str(value).strip())
        except ValueError as exc:
            raise ValidationError(
                self.error_messages["invalid_date"], code="invalid_date"
            ) from exc

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        """Decrypt, then parse the ISO date."""
        text = super().from_db_value(value, expression, connection)
        return self.to_python(text) if text else None

    def get_db_prep_value(
        self, value: Any, connection: Any, prepared: bool = False
    ) -> Any:
        """Encrypt the ISO form; no date is NULL (or ``""`` if not nullable)."""
        day = self.to_python(value)
        if day is None:
            return None if self.null else ""
        return self.seal(day.isoformat(), connection)

    def value_to_string(self, obj: Any) -> str:
        """Serialize as ISO text (fixtures, dumpdata)."""
        day = self.value_from_object(obj)
        return day.isoformat() if day else ""

    def formfield(self, **kwargs: Any) -> Any:
        """Return a date input."""
        from django import forms
        from django.db.models import Field

        return Field.formfield(self, **{"form_class": forms.DateField, **kwargs})


class PersonalJSONField(PersonalTextField):
    """A JSON document stored as one encrypted text."""

    description = _("Personal JSON (encrypted)")

    def to_python(self, value: Any) -> Any:
        """Python values are kept as they are."""
        return value

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        """Decrypt, then parse the JSON (an empty column is ``None``)."""
        text = super().from_db_value(value, expression, connection)
        if text is None or text == "":
            return None
        return json.loads(text)

    def get_db_prep_value(
        self, value: Any, connection: Any, prepared: bool = False
    ) -> Any:
        """Serialize to JSON and encrypt; ``None`` is NULL or ``""``."""
        if value is None:
            return None if self.null else ""
        text = json.dumps(value, cls=DjangoJSONEncoder)
        return self.seal(text, connection)

    def value_to_string(self, obj: Any) -> str:
        """Serialize as JSON text (fixtures, dumpdata)."""
        return json.dumps(self.value_from_object(obj), cls=DjangoJSONEncoder)

    def formfield(self, **kwargs: Any) -> Any:
        """Return a JSON text area."""
        from django import forms
        from django.db.models import Field

        return Field.formfield(self, **{"form_class": forms.JSONField, **kwargs})
