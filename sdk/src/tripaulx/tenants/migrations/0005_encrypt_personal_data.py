"""Existing audit events: actor e-mail, detail and IP encrypted, actor indexed.

Platform key and global pepper (``APP_PII_INDEX_PEPPER``: set it before this
runs). Reversible.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_tenants", "0004_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("tpsdk_tenants", "WorkspaceEvent"),
            decrypt_model("tpsdk_tenants", "WorkspaceEvent"),
        ),
    ]
