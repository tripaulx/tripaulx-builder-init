"""``BlindIndexField``: the searchable shadow of a personal column.

It holds :func:`..index.index` of its source field, computed in ``pre_save``
from the clear attribute, so field order does not matter. ``save()`` with
``update_fields`` naming the source must name the index too:
:func:`index_update_fields` does it (``AbstractTripaulxUser.save`` calls it).
``QuerySet.update()`` and ``bulk_update()`` skip ``pre_save``: refresh the
index explicitly there.

``keep_without_source=True`` is for indexes that outlive their value: a
retention rule empties the source and keeps the index (the audit actor). An
empty source then keeps the stored index on save, backfill and reindex.

The column has a database default too (``db_default=""``): rows inserted by
the previous release during a rolling deploy, which does not know the
column, are accepted and indexed by ``encrypt_personal_data --pending``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import models
from django.utils.translation import gettext_lazy as _

from ..index import LENGTH, index
from ..scope import AUTO, check
from .base import PATH

_DEFAULTS = {
    "max_length": LENGTH,
    "editable": False,
    "blank": True,
    "default": "",
    "db_default": "",
    "db_index": True,
}


class BlindIndexField(models.CharField):
    """HMAC of the normalized value of ``source`` (64 hex chars, or empty).

    Args:
        source: name of the personal field it indexes.
        purpose: normalization and namespace (``"email"``, ``"tax_id"``...).
        scope: must match the scope of the source field.
        keep_without_source: keep the stored index when the source is empty.
    """

    description = _("Blind index of a personal value")

    def __init__(
        self,
        *args: Any,
        source: str = "",
        purpose: str = "",
        scope: str = AUTO,
        keep_without_source: bool = False,
        **kwargs: Any,
    ) -> None:
        """Default to a 64-char, indexed, non-editable column."""
        if not source or not purpose:
            raise TypeError("BlindIndexField needs a source and a purpose.")
        self.source = source
        self.purpose = purpose
        self.scope = check(scope)
        self.keep_without_source = keep_without_source
        for key, value in _DEFAULTS.items():
            kwargs.setdefault(key, value)
        super().__init__(*args, **kwargs)

    def deconstruct(self) -> tuple[str, str, list[Any], dict[str, Any]]:
        """Write only what differs from the defaults."""
        name, _path, args, kwargs = super().deconstruct()
        for key, ours in _DEFAULTS.items():
            actual = getattr(self, key)
            if actual == ours:
                kwargs.pop(key, None)
            else:
                kwargs[key] = actual
        kwargs.update(source=self.source, purpose=self.purpose)
        if self.scope != AUTO:
            kwargs["scope"] = self.scope
        if self.keep_without_source:
            kwargs["keep_without_source"] = True
        return name, f"{PATH}.BlindIndexField", args, kwargs

    def compute(self, model_instance: Any) -> str:
        """Return the index of the instance's current source value.

        With ``keep_without_source``, an empty source keeps the stored index.
        """
        value = getattr(model_instance, self.source)
        if self.keep_without_source and value in (None, ""):
            return getattr(model_instance, self.attname, "") or ""
        return index(value, self.purpose, self.scope)

    def pre_save(self, model_instance: Any, add: bool) -> Any:
        """Recompute the index from the clear source value."""
        value = self.compute(model_instance)
        setattr(model_instance, self.attname, value)
        return value


def blind_index_fields(model: Any) -> list[BlindIndexField]:
    """Return the blind index fields of ``model``."""
    return [f for f in model._meta.concrete_fields if isinstance(f, BlindIndexField)]


def index_update_fields(
    model: Any, update_fields: Iterable[str] | None
) -> list[str] | None:
    """Add to ``update_fields`` the indexes of the sources it names."""
    if update_fields is None:
        return None
    names = list(update_fields)
    for field in blind_index_fields(model):
        if field.source in names and field.name not in names:
            names.append(field.name)
    return names
