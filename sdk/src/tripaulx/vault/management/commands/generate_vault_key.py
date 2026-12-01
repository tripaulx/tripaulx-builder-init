"""Print a new master key for the vault (``VAULT_MASTER_KEY``)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from ...master import generate_master_key


class Command(BaseCommand):
    """Management command entry point."""

    help = "Generate a new master key for the workspace keys of the vault."

    def handle(self, *args: Any, **options: Any) -> None:
        """Print a fresh key and the warning that comes with it."""
        self.stdout.write(
            self.style.SUCCESS(f"VAULT_MASTER_KEY={generate_master_key()}")
        )
        self.stdout.write(
            self.style.WARNING(
                "Keep this key somewhere safe and OUTSIDE the server (a password\n"
                "manager). Losing it means losing every value encrypted with a\n"
                "workspace key. To change it, move the current key to\n"
                "VAULT_PREVIOUS_MASTER_KEYS, set the new one and run\n"
                "`manage.py rewrap_workspace_keys`."
            )
        )
