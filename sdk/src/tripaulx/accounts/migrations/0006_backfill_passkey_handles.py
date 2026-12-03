"""Give every existing account its random passkey user handle.

Batches of 500, one transaction each: a large schema never holds one huge
transaction, and a failure resumes where it stopped. Running it again only
fills the accounts still without a handle. Accounts created later get theirs
at their first passkey registration. Reverse: nothing to undo (the previous
migration drops the table).
"""

import base64
import secrets

from django.conf import settings
from django.db import migrations, transaction

BATCH = 500


def new_handle() -> str:
    """Return base64url (no padding) of 32 random bytes."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def backfill(apps, schema_editor) -> None:
    """Create one handle per account that has none."""
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    users = apps.get_model(app_label, model_name)._base_manager
    handle = apps.get_model("tpsdk_accounts", "PasskeyHandle")
    while True:
        missing = users.filter(passkey_handle__isnull=True).order_by("pk")
        ids = list(missing.values_list("pk", flat=True)[:BATCH])
        if not ids:
            return
        with transaction.atomic():
            handle.objects.bulk_create(
                [handle(user_id=pk, handle=new_handle()) for pk in ids],
                ignore_conflicts=True,
            )


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("tpsdk_accounts", "0005_passkey_handle"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
