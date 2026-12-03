"""Personal data encrypted at rest (tripaulx-sdk, stage A of PII encryption).

The e-mail and names become encrypted text columns (values are kept: the
data migration of the next release encrypts them); the e-mail and the new
tax id get blind indexes, unique per schema (empty indexes never collide).
New optional fields: display name, birth date and tax id. The project's own
``phone`` becomes an encrypted column too.
"""

import django.core.validators
from django.db import migrations, models

import tripaulx.vault.pii.fields
import tripaulx.vault.pii.validators


class Migration(migrations.Migration):
    dependencies = [("users", "0002_user_phone_account_type")]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="phone",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                max_length=20,
                validators=[django.core.validators.RegexValidator("^\\+?[0-9]{8,15}$")],
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=tripaulx.vault.pii.fields.PersonalEmailField(
                index="email_index",
                max_length=254,
                unique=True,
                verbose_name="e-mail address",
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="first_name",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=150, verbose_name="first name"
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="last_name",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True, max_length=150, verbose_name="last name"
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="email", source="email"
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="display_name",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                db_default="",
                default="",
                max_length=150,
                verbose_name="display name",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="birth_date",
            field=tripaulx.vault.pii.fields.PersonalDateField(
                blank=True,
                null=True,
                validators=[tripaulx.vault.pii.validators.validate_birth_date],
                verbose_name="birth date",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="tax_id",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                db_default="",
                default="",
                help_text="Document number of the person (letters and digits).",
                index="tax_id_index",
                max_length=32,
                normalize="tax_id",
                validators=[tripaulx.vault.pii.validators.validate_tax_id],
                verbose_name="tax id",
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="tax_id_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                purpose="tax_id", source="tax_id"
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                condition=models.Q(("email_index", ""), _negated=True),
                fields=("email_index",),
                name="users_user_unique_email_index",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                condition=models.Q(("tax_id_index", ""), _negated=True),
                fields=("tax_id_index",),
                name="users_user_unique_tax_id_index",
            ),
        ),
    ]
