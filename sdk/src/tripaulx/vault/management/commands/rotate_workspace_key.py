"""Give a workspace a new data key (``--schema``), keeping its search pepper."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django_tenants.utils import get_public_schema_name, schema_context

from ...services import keyring


class Command(BaseCommand):
    """Management command entry point."""

    help = "Rotate the data key of one workspace (old values still decrypt)."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare --schema."""
        parser.add_argument("--schema", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        """Add the new version."""
        with schema_context(get_public_schema_name()):
            row = keyring.rotate(options["schema"])
        self.stdout.write(f"{row.workspace_schema}: now on key version {row.version}.")
