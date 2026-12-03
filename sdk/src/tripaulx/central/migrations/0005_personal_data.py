"""Personal data of the central login: global indexes, encrypted IP and agent.

E-mails become index-only (``email`` is emptied by the data migration of the
next stage, never dropped here); IPs and user agents are encrypted with the
platform key.
"""

from django.db import migrations, models

import tripaulx.vault.pii.fields
from tripaulx.vault.pii.migration_ops import strip_ip_masks

NOOP = migrations.RunPython.noop


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_central", "0004_entry_pass_method"),
    ]

    operations = [
        migrations.AddField(
            model_name="centralcode",
            name="email_index",
            field=models.CharField(
                blank=True,
                db_default="",
                db_index=True,
                default="",
                max_length=64,
                verbose_name="e-mail index",
            ),
        ),
        migrations.AddField(
            model_name="centraldevice",
            name="email_index",
            field=models.CharField(
                blank=True,
                db_default="",
                db_index=True,
                default="",
                max_length=64,
                verbose_name="e-mail index",
            ),
        ),
        migrations.AddField(
            model_name="centralsession",
            name="email_index",
            field=models.CharField(
                blank=True,
                db_default="",
                db_index=True,
                default="",
                max_length=64,
                verbose_name="e-mail index",
            ),
        ),
        migrations.AddField(
            model_name="emailproof",
            name="email_index",
            field=models.CharField(
                blank=True,
                db_default="",
                db_index=True,
                default="",
                help_text="Global blind index of the proven address.",
                max_length=64,
                verbose_name="e-mail index",
            ),
        ),
        migrations.AddField(
            model_name="entrypass",
            name="actor_email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="email", scope="platform", source="actor_email"
            ),
        ),
        migrations.AddField(
            model_name="entrypass",
            name="email_index",
            field=models.CharField(
                blank=True,
                db_default="",
                default="",
                max_length=64,
                verbose_name="e-mail index",
            ),
        ),
        migrations.AlterField(
            model_name="centralcode",
            name="email",
            field=models.CharField(
                blank=True,
                default="",
                help_text="No longer written: only the index is kept.",
                max_length=254,
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="centraldevice",
            name="email",
            field=models.CharField(
                blank=True,
                default="",
                help_text="No longer written: only the index is kept.",
                max_length=254,
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="centraldevice",
            name="issued_ip",
            field=tripaulx.vault.pii.fields.PersonalIPField(
                blank=True,
                max_length=45,
                null=True,
                scope="platform",
                verbose_name="issued from",
            ),
        ),
        migrations.AlterField(
            model_name="centraldevice",
            name="user_agent",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=255, scope="platform", verbose_name="user agent"
            ),
        ),
        migrations.AlterField(
            model_name="centralsession",
            name="email",
            field=models.CharField(
                blank=True,
                default="",
                help_text="No longer written: only the index is kept.",
                max_length=254,
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="centralsession",
            name="issued_ip",
            field=tripaulx.vault.pii.fields.PersonalIPField(
                blank=True,
                max_length=45,
                null=True,
                scope="platform",
                verbose_name="issued from",
            ),
        ),
        migrations.AlterField(
            model_name="centralsession",
            name="user_agent",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=255, scope="platform", verbose_name="user agent"
            ),
        ),
        migrations.AlterField(
            model_name="emailproof",
            name="email",
            field=models.CharField(
                blank=True,
                default="",
                help_text="No longer written: only the index is kept.",
                max_length=254,
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="entrypass",
            name="actor_email",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                help_text="Staff member who asked for a staff pass.",
                index="actor_email_index",
                max_length=254,
                scope="platform",
                verbose_name="requested by",
            ),
        ),
        migrations.AlterField(
            model_name="entrypass",
            name="email",
            field=models.CharField(
                blank=True,
                default="",
                help_text="No longer written: only the index is kept.",
                max_length=254,
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="entrypass",
            name="issued_ip",
            field=tripaulx.vault.pii.fields.PersonalIPField(
                blank=True,
                max_length=45,
                null=True,
                scope="platform",
                verbose_name="issued from",
            ),
        ),
        migrations.RunPython(
            strip_ip_masks("tpsdk_central", "CentralDevice", "issued_ip"), NOOP
        ),
        migrations.RunPython(
            strip_ip_masks("tpsdk_central", "CentralSession", "issued_ip"), NOOP
        ),
        migrations.RunPython(
            strip_ip_masks("tpsdk_central", "EntryPass", "issued_ip"), NOOP
        ),
    ]
