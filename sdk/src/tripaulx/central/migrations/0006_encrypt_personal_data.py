"""Existing rows of the central login: e-mails into their index, the rest encrypted.

Codes, sessions, trusted browsers, e-mail proofs and entry passes get the
global blind index of their clear e-mail (``APP_PII_INDEX_PEPPER``: set it
before this runs), then the e-mail is emptied. That part is not reversible:
an address cannot be recovered from its index, so the reverse leaves it.
IPs, user agents and the staff actor are encrypted with the platform key;
the reverse writes them back in clear.
"""

from django.db import migrations

from tripaulx.vault.pii.migration_ops import (
    decrypt_model,
    encrypt_model,
    index_only_model,
)

NOOP = migrations.RunPython.noop


class Migration(migrations.Migration):
    # One transaction per batch of rows (see migration_ops): a large table
    # never holds one huge transaction, and a failure resumes where it stopped.
    atomic = False

    dependencies = [
        ("tpsdk_central", "0005_personal_data"),
        ("tpsdk_vault", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(index_only_model("tpsdk_central", "CentralCode"), NOOP),
        migrations.RunPython(index_only_model("tpsdk_central", "CentralSession"), NOOP),
        migrations.RunPython(index_only_model("tpsdk_central", "CentralDevice"), NOOP),
        migrations.RunPython(index_only_model("tpsdk_central", "EmailProof"), NOOP),
        migrations.RunPython(index_only_model("tpsdk_central", "EntryPass"), NOOP),
        migrations.RunPython(
            encrypt_model("tpsdk_central", "CentralSession"),
            decrypt_model("tpsdk_central", "CentralSession"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_central", "CentralDevice"),
            decrypt_model("tpsdk_central", "CentralDevice"),
        ),
        migrations.RunPython(
            encrypt_model("tpsdk_central", "EntryPass"),
            decrypt_model("tpsdk_central", "EntryPass"),
        ),
    ]
