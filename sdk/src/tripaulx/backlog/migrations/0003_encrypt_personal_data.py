"""Existing requests and outside addresses, encrypted with the workspace key.

Two outside addresses of one workspace that differ only by case stop the
migration with their ids. Reversible.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_backlog", "0002_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("tpsdk_backlog", "BacklogItem"),
            decrypt_model("tpsdk_backlog", "BacklogItem"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_backlog", "NoticeEmail"),
            decrypt_model("tpsdk_backlog", "NoticeEmail"),
        ),
    ]
