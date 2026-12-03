"""Shapes of the error envelope ``{detail, code, ...}``.

Pure functions over the bodies DRF builds, so the handler stays small and the
rules are tested without a request.
"""

from __future__ import annotations

from typing import Any

#: Keys of the envelope; a serializer field with one of these names is only
#: listed inside ``fields``.
RESERVED = frozenset({"detail", "code", "fields"})
INVALID = "invalid"


def first_message(value: Any) -> str:
    """Return the first message found in a (nested) DRF error body."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        items: Any = value.values()
    elif isinstance(value, (list, tuple)):
        items = value
    else:
        return ""
    for item in items:
        found = first_message(item)
        if found:
            return found
    return ""


def validation_body(data: Any) -> dict[str, Any]:
    """Return the envelope of a validation error.

    Every field key stays at the top level (except the reserved names) and is
    repeated in ``fields``; ``code`` is ``invalid`` and ``detail`` the first
    message. A list body (an error not tied to a field) becomes
    ``non_field_errors``.
    """
    fields = dict(data) if isinstance(data, dict) else {"non_field_errors": data}
    body = {key: value for key, value in fields.items() if key not in RESERVED}
    return {**body, "detail": first_message(fields), "code": INVALID, "fields": fields}


def code_of(exc: Any) -> str:
    """Return the stable code of a DRF exception (its own, else the default)."""
    get_codes = getattr(exc, "get_codes", None)
    codes = get_codes() if callable(get_codes) else None
    if isinstance(codes, str) and codes:
        return codes
    return str(getattr(exc, "default_code", "error"))
