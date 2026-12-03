"""Print a new global index pepper for personal data (``APP_PII_INDEX_PEPPER``)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from ...pii.peppers import ENV_NAME, generate_pepper


class Command(BaseCommand):
    """Management command entry point."""

    help = "Generate a new global pepper for the blind indexes of personal data."

    def handle(self, *args: Any, **options: Any) -> None:
        """Print a fresh pepper and the warning that comes with it."""
        self.stdout.write(self.style.SUCCESS(f"{ENV_NAME}={generate_pepper()}"))
        self.stdout.write(
            self.style.WARNING(
                "Keep this pepper somewhere safe and OUTSIDE the server. It\n"
                "matches one person across workspaces; losing it means\n"
                "reindexing the public tables. To change it, move the current\n"
                "value to APP_PII_PREVIOUS_INDEX_PEPPERS, set the new one and\n"
                "run `manage.py reindex_personal_data --global`."
            )
        )
