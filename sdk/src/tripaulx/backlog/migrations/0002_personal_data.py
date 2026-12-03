"""Requests and outside addresses keep their personal data encrypted.

``NoticeEmail`` is unique on its blind index (``<> ''``, so rows not indexed
yet pass) and findable by domain through ``email_domain_index``.
"""

from django.conf import settings
from django.db import migrations, models

import tripaulx.vault.pii.fields


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_backlog", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="noticeemail",
            options={
                "ordering": ["created_at"],
                "verbose_name": "notice e-mail",
                "verbose_name_plural": "notice e-mails",
            },
        ),
        migrations.AddField(
            model_name="noticeemail",
            name="email_domain_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="email_domain", source="email"
            ),
        ),
        migrations.AddField(
            model_name="noticeemail",
            name="email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                db_index=False, purpose="email", source="email"
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="context",
            field=tripaulx.vault.pii.fields.PersonalJSONField(
                blank=True,
                default=dict,
                help_text="Window size, pixel density, browser and theme.",
                verbose_name="technical context",
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="created_by_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                max_length=300, verbose_name="sent by (name)"
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="description",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                verbose_name="description"
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="page_title",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=300, verbose_name="page title"
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="page_url",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=2000, verbose_name="page"
            ),
        ),
        migrations.AlterField(
            model_name="backlogitem",
            name="reply",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                help_text="Visible to whoever sent the request.",
                verbose_name="reply",
            ),
        ),
        migrations.AlterField(
            model_name="noticeemail",
            name="email",
            field=tripaulx.vault.pii.fields.PersonalEmailField(
                index="email_index", max_length=254, verbose_name="e-mail"
            ),
        ),
        migrations.AddConstraint(
            model_name="noticeemail",
            constraint=models.UniqueConstraint(
                condition=models.Q(("email_index", ""), _negated=True),
                fields=("email_index",),
                name="tpsdk_backlog_notice_email_uniq",
            ),
        ),
    ]
