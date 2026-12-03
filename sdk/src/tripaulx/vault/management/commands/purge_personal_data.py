"""Apply the retention of personal data (schedule it daily).

Each app declares its rules (``<app>/personal_data.py``); their settings are
listed in ``docs/privacy.md``. ``--dry-run`` only counts.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from ...services import personal_data
from ._schemas import add_schema_option, report


class Command(BaseCommand):
    """Management command entry point."""

    help = "Delete or empty personal data past its retention (every schema)."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare ``--dry-run`` and ``--schema``."""
        parser.add_argument("--dry-run", action="store_true", help="Only count.")
        add_schema_option(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        """Purge each schema and print the counts per rule."""
        dry_run = options["dry_run"]
        total = 0
        for schema, where in personal_data.plan(options["schemas"]):
            counts = personal_data.purge(schema, where, dry_run=dry_run)
            total += report(self, schema, counts)
        verb = "would be purged" if dry_run else "purged"
        self.stdout.write(self.style.SUCCESS(f"{total} row(s) {verb}."))
