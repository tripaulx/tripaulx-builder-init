"""Wrap every workspace key with the current ``VAULT_MASTER_KEY``.

Run it after changing the master key, with the former one in
``VAULT_PREVIOUS_MASTER_KEYS``. Then the former key can be removed.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand
from django_tenants.utils import get_public_schema_name, schema_context

from ...services import keyring


class Command(BaseCommand):
    """Management command entry point."""

    help = "Re-wrap every workspace key with the current master key."

    def handle(self, *args: Any, **options: Any) -> None:
        """Re-wrap and report how many keys moved."""
        with schema_context(get_public_schema_name()):
            moved = keyring.rewrap_all()
        self.stdout.write(f"{moved} workspace key(s) re-wrapped.")
