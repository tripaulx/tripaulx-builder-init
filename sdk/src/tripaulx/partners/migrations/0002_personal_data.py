"""Seats and client rows keep e-mails encrypted, with global blind indexes.

One active seat per client is now unique on ``(client, email_index)``.
"""

from django.db import migrations, models

import tripaulx.vault.pii.fields


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_partners", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="partnerseat",
            options={
                "ordering": ("created_at", "pk"),
                "verbose_name": "seat",
                "verbose_name_plural": "seats",
            },
        ),
        migrations.RemoveConstraint(
            model_name="partnerseat",
            name="tpsdk_partners_one_active_seat",
        ),
        migrations.AddField(
            model_name="partnerclient",
            name="created_by_email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="email", scope="platform", source="created_by_email"
            ),
        ),
        migrations.AddField(
            model_name="partnerseat",
            name="email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="email", scope="platform", source="email"
            ),
        ),
        migrations.AlterField(
            model_name="partnerclient",
            name="created_by_email",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                index="created_by_email_index",
                max_length=254,
                scope="platform",
                verbose_name="created by",
            ),
        ),
        migrations.AlterField(
            model_name="partnerseat",
            name="email",
            field=tripaulx.vault.pii.fields.PersonalEmailField(
                index="email_index",
                max_length=254,
                scope="platform",
                verbose_name="e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="partnerseat",
            name="granted_by_email",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=254, scope="platform", verbose_name="granted by"
            ),
        ),
        migrations.AlterField(
            model_name="partnerseat",
            name="revoked_by_email",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=254, scope="platform", verbose_name="revoked by"
            ),
        ),
        migrations.AddConstraint(
            model_name="partnerseat",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("revoked_at__isnull", True),
                    models.Q(("email_index", ""), _negated=True),
                ),
                fields=("client", "email_index"),
                name="tpsdk_partners_one_active_seat",
            ),
        ),
    ]
