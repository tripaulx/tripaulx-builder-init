"""Existing invitations and security records, encrypted in every schema.

Workspace key in each workspace, platform key in the public schema
(``migrate_schemas`` sets the schema). Reversible.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import decrypt_model, encrypt_model


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_accounts", "0003_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            encrypt_model("tpsdk_accounts", "Invitation"),
            decrypt_model("tpsdk_accounts", "Invitation"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_accounts", "TrustedDevice"),
            decrypt_model("tpsdk_accounts", "TrustedDevice"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_accounts", "WebAuthnCredential"),
            decrypt_model("tpsdk_accounts", "WebAuthnCredential"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_accounts", "RecoveryCode"),
            decrypt_model("tpsdk_accounts", "RecoveryCode"),
        ),
    ]
