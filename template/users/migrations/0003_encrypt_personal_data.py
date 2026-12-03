"""Existing users: e-mail and names encrypted, e-mail indexed (tripaulx-sdk).

Runs in every schema (``migrate_schemas``): the workspace key and pepper in a
workspace, the platform key and the global pepper (``APP_PII_INDEX_PEPPER``,
set it first) in the public schema. Two users of one schema whose e-mails
differ only by case stop it with their ids: merge them, then migrate again.
Batches of 500 rows, each in its own transaction: it can stop and resume.
Reversible (the reverse writes the values back in clear).
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("users", "0002_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("users", "User"), decrypt_model("users", "User")
        ),
    ]
