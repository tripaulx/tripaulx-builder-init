"""Give every workspace the opaque id of its path-routed URLs.

Three steps, so existing rows get distinct values before the unique index:
add the column empty, fill it, then make it unique and required.
"""

import uuid

from django.db import migrations, models


def fill_public_ids(apps, schema_editor):
    """Give each existing workspace its own id."""
    workspace = apps.get_model("tpsdk_tenants", "Workspace")
    manager = workspace.objects.using(schema_editor.connection.alias)
    for pk in manager.filter(public_id__isnull=True).values_list("pk", flat=True):
        manager.filter(pk=pk).update(public_id=uuid.uuid4())


class Migration(migrations.Migration):
    dependencies = [("tpsdk_tenants", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="workspace",
            name="public_id",
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.RunPython(fill_public_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="workspace",
            name="public_id",
            field=models.UUIDField(
                default=uuid.uuid4,
                editable=False,
                help_text="Opaque id of the workspace in path-routed URLs.",
                unique=True,
                verbose_name="public id",
            ),
        ),
    ]
