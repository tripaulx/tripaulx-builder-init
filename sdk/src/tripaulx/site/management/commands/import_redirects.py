"""``manage.py import_redirects <file.csv> --schema <workspace> [--dry-run]``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django_tenants.utils import schema_context

from tripaulx.site.redirects.importer import import_rows, read_rows


class Command(BaseCommand):
    """Load the redirects of the old site from a CSV (columns from,to)."""

    help = "Load the old site's redirects from a CSV with the columns from,to."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the file, the schema and the dry run."""
        parser.add_argument("csv_file", type=Path)
        parser.add_argument("--schema", default="public", help="Workspace slug.")
        parser.add_argument("--dry-run", action="store_true", help="Check only.")

    def handle(self, *args: Any, **options: Any) -> None:
        """Check every line, then create or update the redirects."""
        path: Path = options["csv_file"]
        if not path.is_file():
            raise CommandError(f"{path} does not exist")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            try:
                rows = read_rows(handle)
            except ValueError as error:
                raise CommandError(str(error)) from error
        with schema_context(options["schema"]):
            report = import_rows(rows, dry_run=options["dry_run"])
        for error in report.errors:
            self.stderr.write(error)
        if report.errors:
            raise CommandError(f"{len(report.errors)} problem(s); nothing was saved.")
        prefix = "would be " if options["dry_run"] else ""
        self.stdout.write(
            f"{report.created} {prefix}created, {report.updated} {prefix}updated, "
            f"{report.unchanged} unchanged."
        )
