"""Turn a workspace into a partner, or switch that off (idempotent).

Usage::

    manage.py make_partner --schema acme
    manage.py make_partner --schema acme --off

A partner may create client workspaces and seat its members in them. Switching
it off hides its partner endpoints; its clients and seats are left as they are.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django_tenants.utils import get_public_schema_name, schema_context

from tripaulx.tenants.models import Workspace

from ...models import Partner


class Command(BaseCommand):
    """Management command entry point."""

    help = "Make a workspace a partner (or switch it off with --off)."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare --schema and --off."""
        parser.add_argument("--schema", required=True)
        parser.add_argument("--off", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        """Create, switch on or switch off the partner row of the workspace."""
        schema = options["schema"]
        with schema_context(get_public_schema_name()):
            workspace = Workspace.objects.filter(schema_name=schema).first()
            if workspace is None or schema == get_public_schema_name():
                raise CommandError(f"No workspace with the schema '{schema}'.")
            partner, _created = Partner.objects.update_or_create(
                workspace=workspace, defaults={"is_active": not options["off"]}
            )
        state = "a partner" if partner.is_active else "no longer a partner"
        self.stdout.write(f"{workspace.name} ({schema}) is {state}.")
