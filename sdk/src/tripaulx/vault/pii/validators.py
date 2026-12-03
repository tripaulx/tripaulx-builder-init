"""Validators of personal values: tax ids (pluggable) and birth dates.

Tax ids are validated on their normalized form (letters and digits). The
checks run come from ``PII_TAX_ID_VALIDATORS`` (dotted paths), so a project
picks the rules of its country; :func:`br_cpf` ships with the SDK, off by
default.
"""

from __future__ import annotations

from collections.abc import Callable
import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

from ..conf import app_settings
from .normalize import normalize_tax_id

TAX_ID_MIN = 3
TAX_ID_MAX = 32
BIRTH_YEAR_MIN = 1900


def _configured() -> list[Callable[[str], Any]]:
    return [import_string(path) for path in app_settings.PII_TAX_ID_VALIDATORS]


def validate_tax_id(value: str) -> None:
    """Check a document number: size, then every configured validator."""
    if not value:
        return
    normalized = normalize_tax_id(value)
    if not TAX_ID_MIN <= len(normalized) <= TAX_ID_MAX:
        raise ValidationError(_("Enter a valid document number."), code="tax_id")
    for check in _configured():
        check(normalized)


def _cpf_digit(digits: str) -> int:
    weight = len(digits) + 1
    total = sum(int(d) * (weight - i) for i, d in enumerate(digits))
    rest = (total * 10) % 11
    return 0 if rest == 10 else rest


def br_cpf(value: str) -> None:
    """Brazilian CPF: 11 digits, not all equal, with both check digits right."""
    digits = normalize_tax_id(value)
    valid = (
        len(digits) == 11
        and digits.isdigit()
        and len(set(digits)) > 1
        and _cpf_digit(digits[:9]) == int(digits[9])
        and _cpf_digit(digits[:10]) == int(digits[10])
    )
    if not valid:
        raise ValidationError(_("Enter a valid CPF."), code="tax_id")


def validate_birth_date(value: datetime.date | None) -> None:
    """Refuse a birth date in the future or before 1900."""
    if value is None:
        return
    if value > timezone.localdate() or value.year < BIRTH_YEAR_MIN:
        raise ValidationError(_("Enter a valid birth date."), code="birth_date")
