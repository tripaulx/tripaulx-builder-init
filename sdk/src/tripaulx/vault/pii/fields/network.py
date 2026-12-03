"""``PersonalIPField``: an IP address stored encrypted.

It replaces ``GenericIPAddressField`` on rows that keep who connected from
where (sessions, trusted devices, the audit trail). The clear value is
validated and normalized (no mask, IPv6 compressed) before it is encrypted.
A legacy value converted from ``inet`` to text (``"1.2.3.4/32"``) is read
without its mask.
"""

from __future__ import annotations

from typing import Any

from django.core import validators
from django.utils.translation import gettext_lazy as _

from ..network import clean_ip
from .base import PersonalTextField

#: Longest text form of an IPv6 address (with an embedded IPv4).
IP_MAX_LENGTH = 45


class PersonalIPField(PersonalTextField):
    """An IPv4 or IPv6 address, encrypted at rest; empty is ``NULL``."""

    default_validators = [validators.validate_ipv46_address]
    description = _("Personal IP address (encrypted)")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Default to a nullable column of ``IP_MAX_LENGTH`` characters."""
        kwargs.setdefault("max_length", IP_MAX_LENGTH)
        kwargs.setdefault("null", True)
        kwargs.setdefault("blank", True)
        super().__init__(*args, **kwargs)

    def to_python(self, value: Any) -> str | None:
        """Return the normalized address, or ``None`` for an empty value."""
        if value is None or str(value).strip() == "":
            return None
        return clean_ip(str(value)) or str(value).strip()

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        """Decrypt, then drop a mask left by the ``inet`` to text conversion."""
        text = super().from_db_value(value, expression, connection)
        if not text:
            return None
        return str(text).split("/", 1)[0]

    def get_db_prep_value(
        self, value: Any, connection: Any, prepared: bool = False
    ) -> Any:
        """Encrypt the normalized address; no address is ``NULL`` (or ``""``)."""
        address = self.to_python(value)
        if address is None:
            return None if self.null else ""
        return super().get_db_prep_value(address, connection, prepared)
