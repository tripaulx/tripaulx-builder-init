"""Write personal values back in clear (the reverse of a data migration).

Raw ``UPDATE`` per row: the field would encrypt again on save. It runs
before the reverse ``AlterField`` of the schema migration turns the columns
back into ``varchar``/``inet``/``jsonb``, which need clear values.
"""

from __future__ import annotations

from typing import Any

from ..fields import PersonalTextField
from .rows import batches, personal_fields


def _clear_text(field: PersonalTextField, row: Any) -> Any:
    value = getattr(row, field.attname)
    if value is None or isinstance(value, str):
        return value
    return field.value_to_string(row)


def decrypt_rows(model: Any, connection: Any) -> int:
    """Write every personal value back in clear; return rows written."""
    fields = personal_fields(model)
    if not fields:
        return 0
    quote = connection.ops.quote_name
    table, pk = quote(model._meta.db_table), quote(model._meta.pk.column)
    sets = ", ".join(f"{quote(f.column)} = %s" for f in fields)
    sql = f"UPDATE {table} SET {sets} WHERE {pk} = %s"  # noqa: S608 - from _meta
    written = 0
    with connection.cursor() as cursor:
        for rows in batches(model._base_manager.all()):
            for row in rows:
                cursor.execute(sql, [*(_clear_text(f, row) for f in fields), row.pk])
            written += len(rows)
    return written
