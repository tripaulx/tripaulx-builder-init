"""Drop the ``/32`` mask that ``inet::text`` leaves on converted IP columns."""

from __future__ import annotations

from typing import Any

from ...services.cipher import BOUND_SQL_PATTERN


def strip_masks(model: Any, column: str, schema_editor: Any) -> None:
    """Remove the mask of every clear value of ``column`` (ciphertexts skipped)."""
    quote = schema_editor.connection.ops.quote_name
    table, name = quote(model._meta.db_table), quote(column)
    schema_editor.execute(
        f"UPDATE {table} SET {name} = split_part({name}, '/', 1) "
        f"WHERE strpos({name}, '/') > 0 AND {name} !~ %s",
        [BOUND_SQL_PATTERN],
    )
