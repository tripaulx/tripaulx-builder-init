"""Encrypt personal data still in clear, check it, or re-encrypt it.

- ``--pending`` (the default): encrypt clear values, fill missing indexes,
  copy the clear e-mails of index-only tables into their index and redact
  the admin history, in every schema. Cheap when nothing is left; the
  template's entrypoint runs it right after ``migrate_schemas``.
- ``--check``: report what is left (clear values, missing or stale indexes)
  and fail if anything is.
- ``--reencrypt``: write every value again with the active key version, after
  ``rotate_workspace_key`` (to retire a leaked key).
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from ...services import personal_data
from ._schemas import add_schema_option, report


class Command(BaseCommand):
    """Management command entry point."""

    help = "Encrypt personal data still stored in clear (every schema)."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the mode and ``--schema``."""
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--pending", action="store_true", help="Default mode.")
        mode.add_argument("--check", action="store_true")
        mode.add_argument("--reencrypt", action="store_true")
        add_schema_option(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        """Run the mode over each schema and print the counts."""
        if options["check"]:
            job, done = personal_data.check, "left to fix"
        elif options["reencrypt"]:
            job, done = personal_data.reencrypt, "re-encrypted"
        else:
            job, done = personal_data.encrypt, "encrypted or indexed"
        total = 0
        for schema, where in personal_data.plan(options["schemas"]):
            total += report(self, schema, job(schema, where))
        if options["check"] and total:
            raise CommandError(
                f"{total} row(s) {done}: run `manage.py encrypt_personal_data` "
                "(stale indexes: `manage.py reindex_personal_data`)."
            )
        self.stdout.write(self.style.SUCCESS(f"{total} row(s) {done}."))
