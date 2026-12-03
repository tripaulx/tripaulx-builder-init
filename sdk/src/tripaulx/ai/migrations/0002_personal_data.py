"""AI usage content, error texts and actor labels encrypted per workspace."""

from django.db import migrations

import tripaulx.vault.pii.fields


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_ai", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="aievent",
            name="error_detail",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", verbose_name="technical detail"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="error_message",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", verbose_name="error message"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="input_text",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", verbose_name="input"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="output_text",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", verbose_name="output"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="raw_response",
            field=tripaulx.vault.pii.fields.PersonalJSONField(
                blank=True, null=True, verbose_name="raw response"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="system_prompt",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", verbose_name="system prompt"
            ),
        ),
        migrations.AlterField(
            model_name="aievent",
            name="user_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=254, verbose_name="user (name)"
            ),
        ),
        migrations.AlterField(
            model_name="aikey",
            name="closed_by_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", max_length=254, verbose_name="closed by (name)"
            ),
        ),
        migrations.AlterField(
            model_name="aikey",
            name="created_by_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, default="", max_length=254, verbose_name="added by (name)"
            ),
        ),
        migrations.AlterField(
            model_name="skillversion",
            name="published_by_label",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                default="",
                max_length=254,
                verbose_name="published by (name)",
            ),
        ),
    ]
