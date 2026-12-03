"""Run migrations backwards and forwards inside a test (rolled back after it).

The data migrations of personal data are tested on rows written as a release
before encryption left them: migrate the app back, write clear rows, migrate
forward again. Everything happens in the test's transaction.
"""

from __future__ import annotations

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def migrate(*targets: tuple[str, str]) -> None:
    """Move the current schema to ``targets`` (``(app_label, migration)``)."""
    executor = MigrationExecutor(connection)
    executor.migrate(list(targets))


def settle() -> None:
    """Check deferred constraints now: ``ALTER TABLE`` refuses pending ones.

    Back to ``DEFERRED`` afterwards, as in a real ``migrate``: staying
    ``IMMEDIATE`` would hide writes of the migrations that queue new events.
    """
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")


def historical(target: tuple[str, str], label: str) -> type:
    """Return model ``label`` (``app.Model``) as it was at migration ``target``.

    Rows of a release before a later column was added must be written with it.
    """
    state = MigrationExecutor(connection).loader.project_state(target)
    return state.apps.get_model(label)


def update_raw(model: type, pk: object, **columns: object) -> None:
    """Write ``columns`` of one row as is, bypassing the model fields."""
    quote = connection.ops.quote_name
    sets = ", ".join(f"{quote(name)} = %s" for name in columns)
    table, key = quote(model._meta.db_table), quote(model._meta.pk.column)
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {table} SET {sets} WHERE {key} = %s",  # noqa: S608 - _meta
            [*columns.values(), pk],
        )
