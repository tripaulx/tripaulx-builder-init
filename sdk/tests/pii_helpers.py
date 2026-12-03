"""Helpers of the personal-data tests: read rows as the database holds them."""

from __future__ import annotations

from typing import Any

from django.db import connection

from tripaulx.vault.pii.crypto import is_ciphertext


def raw_rows(model: Any) -> list[dict[str, Any]]:
    """Return every row of ``model`` in the current schema, as stored."""
    table = connection.ops.quote_name(model._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM {table}")  # noqa: S608 - table from _meta
        names = [column.name for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def raw_value(model: Any, pk: Any, column: str) -> Any:
    """Return one stored column of one row of ``model``."""
    for row in raw_rows(model):
        if str(row[model._meta.pk.column]) == str(pk):
            return row[column]
    raise LookupError(pk)


def assert_absent(model: Any, *needles: str) -> None:
    """Fail if any clear text stored in ``model`` contains one of ``needles``.

    Ciphertexts are skipped: random base64 may spell a short needle.
    """
    for row in raw_rows(model):
        for column, value in row.items():
            if is_ciphertext(value):
                continue
            text = str(value or "").casefold()
            for needle in needles:
                assert needle.casefold() not in text, (model.__name__, column)


def assert_encrypted(model: Any, pk: Any, *columns: str) -> None:
    """Fail unless each column of the row is a vault ciphertext."""
    for column in columns:
        value = raw_value(model, pk, column)
        assert is_ciphertext(value), (model.__name__, column, value)
