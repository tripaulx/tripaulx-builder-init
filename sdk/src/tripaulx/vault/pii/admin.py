"""``PersonalDataAdminMixin``: admin screens over encrypted personal fields.

- Search: ``pii_search = {"email": "email"}`` (query path -> purpose) finds
  rows by the *exact* value, through the blind index. Tables that keep only
  an index (no encrypted copy) use ``pii_index_search = {"email_index":
  ("email", "platform")}`` (index column -> purpose, scope). Other
  ``search_fields`` keep Django's usual search.
- Sorting: personal columns are never sortable (they hold ciphertexts).
- History: ``LogEntry.object_repr`` is written as ``"<verbose name> #<pk>"``,
  never ``str(obj)`` (which may be an e-mail).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.core.exceptions import FieldDoesNotExist
from django.db.models import Q, QuerySet
from django.http import HttpRequest

from .fields import PersonalTextField
from .index import candidates

_PLAIN_ONLY = "_tpsdk_pii_plain_search"


class _Redacted:
    """Stands for a model instance in the admin log, without its text."""

    def __init__(self, obj: Any) -> None:
        self.pk = obj.pk
        self._meta = obj._meta

    def __str__(self) -> str:
        return f"{self._meta.verbose_name} #{self.pk}"


def is_personal(model: Any, name: str) -> bool:
    """Whether ``name`` is a personal (encrypted) field of ``model``."""
    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return False
    return isinstance(field, PersonalTextField)


class PersonalDataAdminMixin:
    """Mix into a ``ModelAdmin`` whose model has personal fields."""

    #: Query path -> purpose; searched by exact value through the index.
    pii_search: dict[str, str] = {}
    #: Index column -> (purpose, scope), for rows that keep only an index.
    pii_index_search: dict[str, tuple[str, str]] = {}

    def get_search_fields(self, request: HttpRequest) -> Any:
        """Personal paths count as search fields (so the box is shown)."""
        fields = tuple(super().get_search_fields(request))  # type: ignore[misc]
        personal = (*self.pii_search, *self.pii_index_search)
        plain = tuple(f for f in fields if f not in personal)
        if getattr(request, _PLAIN_ONLY, False):
            return plain
        return plain + personal

    def _pii_matches(self, queryset: QuerySet, term: str) -> QuerySet:
        query = Q()
        for path, purpose in self.pii_search.items():
            if purpose.startswith("email") and "@" not in term:
                continue
            query |= Q(**{path: term})
        for column, (purpose, scope) in self.pii_index_search.items():
            if purpose.startswith("email") and "@" not in term:
                continue
            found = candidates(term, purpose, scope)
            if found:
                query |= Q(**{f"{column}__in": found})
        return queryset.filter(query) if query else queryset.none()

    def get_search_results(
        self, request: HttpRequest, queryset: QuerySet, search_term: str
    ) -> tuple[QuerySet, bool]:
        """Usual search on plain fields, OR exact match on personal ones."""
        term = (search_term or "").strip()
        if not term:
            return queryset, False
        setattr(request, _PLAIN_ONLY, True)
        try:
            plain = self.get_search_fields(request)
            found, duplicates = queryset.none(), False
            if plain:
                found, duplicates = super().get_search_results(  # type: ignore[misc]
                    request, queryset, search_term
                )
        finally:
            delattr(request, _PLAIN_ONLY)
        if not self.pii_search and not self.pii_index_search:
            return found, duplicates
        return found | self._pii_matches(queryset, term), duplicates

    def get_sortable_by(self, request: HttpRequest) -> Iterable[str]:
        """Every listed column but the personal ones."""
        listed = super().get_sortable_by(request)  # type: ignore[misc]
        model = self.model  # type: ignore[attr-defined]
        return [name for name in listed if not is_personal(model, name)]

    def log_addition(self, request: HttpRequest, obj: Any, message: Any) -> Any:
        """Log the addition without the object's text."""
        return super().log_addition(request, _Redacted(obj), message)  # type: ignore[misc]

    def log_change(self, request: HttpRequest, obj: Any, message: Any) -> Any:
        """Log the change without the object's text."""
        return super().log_change(request, _Redacted(obj), message)  # type: ignore[misc]

    def log_deletions(self, request: HttpRequest, queryset: Any) -> Any:
        """Log deletions without the objects' text."""
        hidden = [_Redacted(obj) for obj in queryset]
        return super().log_deletions(request, hidden)  # type: ignore[misc]
