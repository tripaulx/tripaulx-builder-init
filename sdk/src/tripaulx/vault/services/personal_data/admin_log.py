"""Remove personal text from the admin history (``django_admin_log``).

``LogEntry.object_repr`` is ``str(obj)`` when the entry is written: for a
user, the e-mail. ``PersonalDataAdminMixin`` writes ``"<verbose name> #<pk>"``
from now on; this rewrites the older entries of models with personal data.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.db.models import F, Value
from django.db.models.functions import Concat


def _entries(models: list[Any]) -> list[tuple[Any, Any]]:
    """Pair each model with its admin log rows (content types are per schema)."""
    if not apps.is_installed("django.contrib.admin"):
        return []
    from django.contrib.admin.models import LogEntry
    from django.contrib.contenttypes.models import ContentType

    pairs = []
    for model in models:
        found = ContentType.objects.filter(
            app_label=model._meta.app_label, model=model._meta.model_name
        ).first()
        if found is not None:
            pairs.append((model, LogEntry.objects.filter(content_type=found)))
    return pairs


def _unredacted(entries: Any) -> Any:
    return entries.exclude(object_repr__endswith=Concat(Value(" #"), F("object_id")))


def pending_entries(models: list[Any]) -> int:
    """Count admin log rows of ``models`` that still show the object's text."""
    return sum(_unredacted(rows).count() for _model, rows in _entries(models))


def scrub(models: list[Any]) -> int:
    """Rewrite the ``object_repr`` of those rows; return how many."""
    written = 0
    for model, rows in _entries(models):
        label = f"{model._meta.verbose_name} #"
        written += _unredacted(rows).update(
            object_repr=Concat(Value(label), F("object_id"))
        )
    return written
