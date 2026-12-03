"""Existing seats and clients: e-mails encrypted with the platform key, indexed.

Global pepper (``APP_PII_INDEX_PEPPER``: set it before this runs). Two active
seats of one client whose e-mails differ only by case stop the migration
with their ids. Reversible.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_partners", "0002_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("tpsdk_partners", "PartnerClient"),
            decrypt_model("tpsdk_partners", "PartnerClient"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_partners", "PartnerSeat"),
            decrypt_model("tpsdk_partners", "PartnerSeat"),
        ),
    ]
