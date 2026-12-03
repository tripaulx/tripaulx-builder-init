"""Shared options and output of the personal-data commands."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser


def add_schema_option(parser: CommandParser) -> None:
    """Declare ``--schema`` (repeatable; the public schema is ``public``)."""
    parser.add_argument(
        "--schema",
        action="append",
        dest="schemas",
        help="Only this schema (repeatable; 'public' is the public schema). "
        "Default: the public schema and every workspace.",
    )


def report(command: BaseCommand, schema: str, counts: dict[str, Any]) -> int:
    """Print the counts of one schema; return their total."""
    for label, count in sorted(counts.items()):
        command.stdout.write(f"{schema}: {label}: {count}")
    return sum(counts.values())
