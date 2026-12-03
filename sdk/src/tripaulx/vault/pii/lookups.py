"""Lookups of personal fields, compiled into comparisons on the blind index.

``filter(email="Ana@Example.com")`` becomes ``email_index IN (%s)``. The
index is computed in ``as_sql`` with the schema of the connection that runs
the query, so a lazy queryset evaluated in another schema is still right.
Comparisons are therefore case-insensitive (the index normalizes), and
``exact`` and ``iexact`` behave the same.

``is_clear`` is for backfills: ``filter(email__is_clear=True)`` matches rows
whose stored value is not empty and not a context-bound (``tv2``) ciphertext.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import EmptyResultSet, FieldError
from django.db.models import Lookup
from django.db.models.expressions import Col

from ..services.cipher import BOUND_SQL_PATTERN
from .index import candidates


def _column(lookup: Lookup) -> Col:
    """Return the column the lookup compares (a plain field, no expression)."""
    if not isinstance(lookup.lhs, Col):
        raise FieldError("Personal fields are compared column to value only.")
    return lookup.lhs


class IndexedLookup(Lookup):
    """Base: compare through the index field named by the personal field."""

    prepare_rhs = False

    def get_prep_lookup(self) -> Any:
        """Refuse expressions and subqueries: only values can be indexed."""
        if hasattr(self.rhs, "resolve_expression"):
            raise FieldError("Personal fields are compared with values only.")
        return self.rhs

    def compared(self) -> list[str]:
        """Return the compared values, as text."""
        return [] if self.rhs is None else [str(self.rhs)]

    def as_sql(self, compiler: Any, connection: Any) -> tuple[str, tuple[Any, ...]]:
        """Compile to ``<index> IN (...)`` (or ``<column> = ''`` for empty)."""
        column = _column(self)
        field = column.target
        values = self.compared()
        filled = [value for value in values if value != ""]
        if values and not filled:
            sql, params = compiler.compile(column)
            return f"{sql} = %s", (*params, "")
        if not field.index_field_name:
            raise FieldError(
                f"{field.model.__name__}.{field.name} has no blind index: it "
                "cannot be searched by value."
            )
        target = field.model._meta.get_field(field.index_field_name)
        digests: list[str] = []
        for value in filled:
            digests += candidates(value, target.purpose, target.scope, connection)
        digests = list(dict.fromkeys(digests))
        if not digests:
            raise EmptyResultSet
        sql, params = compiler.compile(Col(column.alias, target))
        marks = ", ".join(["%s"] * len(digests))
        return f"{sql} IN ({marks})", (*params, *digests)


class IndexedExact(IndexedLookup):
    """``field=value`` through the index."""

    lookup_name = "exact"


class IndexedIExact(IndexedLookup):
    """``field__iexact=value``: the index already ignores case."""

    lookup_name = "iexact"


class IndexedIn(IndexedLookup):
    """``field__in=[...]`` through the index."""

    lookup_name = "in"

    def get_prep_lookup(self) -> Any:
        """Take a list of values (never a subquery)."""
        rhs = super().get_prep_lookup()
        if isinstance(rhs, (str, bytes)):
            raise FieldError("The 'in' lookup takes a list of values.")
        return [value for value in rhs if value is not None]

    def compared(self) -> list[str]:
        """Return every compared value, as text."""
        return [str(value) for value in self.rhs]


class IsClear(Lookup):
    """``field__is_clear=True``: filled and not a ``tv2`` ciphertext (backfill).

    A value that only starts like one (``tv1.ana@example.com``) is clear.
    """

    lookup_name = "is_clear"
    prepare_rhs = False

    def as_sql(self, compiler: Any, connection: Any) -> tuple[str, tuple[Any, ...]]:
        """Compile to a PostgreSQL regular expression on the ciphertext shape."""
        sql, params = compiler.compile(_column(self))
        pattern = BOUND_SQL_PATTERN
        if self.rhs:
            return f"({sql} <> '' AND {sql} !~ %s)", (*params, *params, pattern)
        return f"({sql} = '' OR {sql} ~ %s)", (*params, *params, pattern)


PERSONAL_LOOKUPS: dict[str, type[Lookup]] = {
    lookup.lookup_name: lookup
    for lookup in (IndexedExact, IndexedIExact, IndexedIn, IsClear)
}
