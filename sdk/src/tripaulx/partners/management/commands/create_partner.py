r"""Create a partner workspace and invite its owner, in one step.

Usage::

    manage.py create_partner --name "Acme Accounting" \
        --owner-email ana@example.com --owner-name "Ana Souza" [--slug acme]

The same service as the platform API (``api/platform/partners/``): the
workspace is created, marked partner and its owner is e-mailed an invitation
with the role owner. ``--actor`` (default ``cli``) is who the audit trail
records. Without a request the invitation link has no port, and its scheme is
``https`` unless ``DEBUG`` is on without ``SECURE_SSL_REDIRECT`` (then ``http``).
``make_partner`` still turns an existing workspace into a partner.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from tripaulx.accounts.services.errors import AccountsError

from ...services import platform


class Command(BaseCommand):
    """Management command entry point."""

    help = "Create a partner workspace and e-mail its owner an invitation."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the workspace, its owner and the actor."""
        parser.add_argument("--name", required=True, help="Workspace name.")
        parser.add_argument("--owner-email", required=True)
        parser.add_argument("--owner-name", required=True)
        parser.add_argument("--slug", default="", help="Default: from the name.")
        parser.add_argument(
            "--actor", default="cli", help="Who the audit trail records (cli)."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Create the partner, or explain why not."""
        try:
            partner = platform.create_partner(
                name=options["name"],
                slug=options["slug"],
                owner_email=options["owner_email"],
                owner_name=options["owner_name"],
                actor=options["actor"],
            )
        except AccountsError as exc:
            raise CommandError(f"{exc.message} ({exc.code})") from exc
        workspace = partner.workspace
        self.stdout.write(
            f"{workspace.name} ({workspace.schema_name}) is a partner; "
            f"{options['owner_email']} was invited as owner."
        )
