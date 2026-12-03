"""The audit trail keeps the actor, the detail and the IP encrypted.

Platform key; ``actor_email_index`` (global pepper) finds one person's trail.
"""

from django.db import migrations

import tripaulx.vault.pii.fields
from tripaulx.vault.pii.migration_ops import strip_ip_masks

NOOP = migrations.RunPython.noop


class Migration(migrations.Migration):
    dependencies = [
        ("tpsdk_tenants", "0003_workspace_event"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspaceevent",
            name="actor_email_index",
            field=tripaulx.vault.pii.fields.BlindIndexField(
                keep_without_source=True,
                purpose="email",
                scope="platform",
                source="actor_email",
            ),
        ),
        migrations.AlterField(
            model_name="workspaceevent",
            name="actor_email",
            field=tripaulx.vault.pii.fields.PersonalTextField(
                blank=True,
                index="actor_email_index",
                max_length=254,
                scope="platform",
                verbose_name="actor e-mail",
            ),
        ),
        migrations.AlterField(
            model_name="workspaceevent",
            name="detail",
            field=tripaulx.vault.pii.fields.PersonalJSONField(
                blank=True, default=dict, scope="platform", verbose_name="detail"
            ),
        ),
        migrations.AlterField(
            model_name="workspaceevent",
            name="ip_address",
            field=tripaulx.vault.pii.fields.PersonalIPField(
                blank=True,
                max_length=45,
                null=True,
                scope="platform",
                verbose_name="IP address",
            ),
        ),
        migrations.RunPython(
            strip_ip_masks("tpsdk_tenants", "WorkspaceEvent", "ip_address"), NOOP
        ),
    ]
