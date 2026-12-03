"""Existing AI usage content and actor labels, encrypted with the workspace key.

The largest table: rows are written in batches, each in its own transaction,
so the migration can stop and resume. Reversible.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_ai", "0002_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("tpsdk_ai", "AIEvent"), decrypt_model("tpsdk_ai", "AIEvent")
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_ai", "AIKey"), decrypt_model("tpsdk_ai", "AIKey")
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_ai", "SkillVersion"),
            decrypt_model("tpsdk_ai", "SkillVersion"),
        ),
    ]
