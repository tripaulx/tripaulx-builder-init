"""Personal data of invitations and security records, encrypted per workspace.

Runs in every schema (``migrate_schemas``): the invitee's e-mail and name, the
labels typed by people, the IP and user agent of trusted devices.
"""

from django.conf import settings
from django.db import migrations, models

import tripaulx.vault.pii.fields
from tripaulx.vault.pii.migration_ops import strip_ip_masks

NOOP = migrations.RunPython.noop


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_accounts", "0002_invitation_full_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name="invitation",
            name="tpsdk_accou_email_bb17e1_idx",
        ),
        migrations.AddField(
            model_name="invitation",
            name="email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                db_index=False, purpose="email", source="email"
            ),
        ),
        migrations.AlterField(
            model_name="invitation",
            name="email",
            field=tripaulx.vault.pii.fields.PersonalEmailField(
                index="email_index", max_length=254, verbose_name="e-mail address"
            ),
        ),
        migrations.AlterField(
            model_name="invitation",
            name="full_name",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                default="",
                help_text="Name given by whoever invited; the invitee's own name wins.",
                max_length=301,
                verbose_name="full name",
            ),
        ),
        migrations.AlterField(
            model_name="recoverycode",
            name="label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=120, verbose_name="label"
            ),
        ),
        migrations.AlterField(
            model_name="trusteddevice",
            name="device_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=120, verbose_name="device label"
            ),
        ),
        migrations.AlterField(
            model_name="trusteddevice",
            name="ip_address",
            field=tripaulx.vault.pii.fields.PersonalIPField(
                blank=True, max_length=45, null=True, verbose_name="IP address"
            ),
        ),
        migrations.AlterField(
            model_name="trusteddevice",
            name="user_agent",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, verbose_name="user agent"
            ),
        ),
        migrations.AlterField(
            model_name="webauthncredential",
            name="name",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                default="Passkey", max_length=120, verbose_name="name"
            ),
        ),
        migrations.AddIndex(
            model_name="invitation",
            index=models.Index(
                fields=["email_index", "accepted_at"],
                name="tpsdk_accou_email_i_c71060_idx",
            ),
        ),
        migrations.RunPython(
            strip_ip_masks("tpsdk_accounts", "TrustedDevice", "ip_address"), NOOP
        ),
    ]
