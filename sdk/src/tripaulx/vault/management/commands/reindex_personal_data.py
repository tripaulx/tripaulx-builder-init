"""Recompute the blind indexes of personal data (after a pepper change).

``--global`` recomputes the public schema only (the global pepper,
``APP_PII_INDEX_PEPPER``): run it right after the deploy that moves the old
pepper to ``APP_PII_PREVIOUS_INDEX_PEPPERS``. ``--schema`` picks schemas;
with neither, every schema is recomputed.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django_tenants.utils import get_public_schema_name

from ...services import personal_data
from ._schemas import add_schema_option, report


class Command(BaseCommand):
    """Management command entry point."""

    help = "Recompute the blind indexes of personal data."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare ``--global`` and ``--schema``."""
        parser.add_argument(
            "--global",
            action="store_true",
            dest="global_only",
            help="Only the public schema (indexes of the global pepper).",
        )
        add_schema_option(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        """Reindex each schema and print the rows that changed."""
        schemas = options["schemas"]
        if options["global_only"]:
            schemas = [get_public_schema_name()]
        total = 0
        for schema, where in personal_data.plan(schemas):
            total += report(self, schema, personal_data.reindex(schema, where))
        self.stdout.write(self.style.SUCCESS(f"{total} row(s) reindexed."))
