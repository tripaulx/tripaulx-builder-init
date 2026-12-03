"""Find the personal data of the project: models by their fields, rules by app.

Models with a personal field (``PersonalTextField`` and subclasses) or a
``BlindIndexField`` are found by inspection, the project's own included.
Rules (:mod:`.specs`) come from the ``personal_data`` module of each
installed app, imported on first use, so the vault imports no app.
"""

from __future__ import annotations

from functools import cache
from importlib import import_module
from types import ModuleType
from typing import Any

from django.apps import apps
from django.conf import settings
from django.utils.module_loading import module_has_submodule
from django_tenants.utils import app_labels

from ...pii.fields import BlindIndexField, PersonalTextField
from .specs import BOTH, PUBLIC, TENANT, IndexOnly, Purge, Reindex

MODULE = "personal_data"


@cache
def _modules() -> tuple[ModuleType, ...]:
    found = []
    for config in apps.get_app_configs():
        if module_has_submodule(config.module, MODULE):
            found.append(import_module(f"{config.name}.{MODULE}"))
    return tuple(found)


def _declared(name: str) -> list[Any]:
    return [spec for module in _modules() for spec in getattr(module, name, ())]


def index_only() -> list[IndexOnly]:
    """Every index-only column declared by an app (public schema)."""
    return _declared("INDEX_ONLY")


def purges(where: str) -> list[Purge]:
    """Retention rules that run in ``where`` (``public`` or ``tenant``)."""
    return [spec for spec in _declared("PURGES") if spec.where in (where, BOTH)]


def reindexers(where: str) -> list[Reindex]:
    """Extra reindex steps that run in ``where``."""
    return [spec for spec in _declared("REINDEX") if spec.where in (where, BOTH)]


def has_personal_data(model: Any) -> bool:
    """Whether ``model`` stores a personal field or a blind index."""
    kinds = (PersonalTextField, BlindIndexField)
    return any(isinstance(f, kinds) for f in model._meta.concrete_fields)


def lives_in(model: Any, where: str) -> bool:
    """Whether ``model`` has a table in the public or in workspace schemas."""
    names = settings.SHARED_APPS if where == PUBLIC else settings.TENANT_APPS
    return model._meta.app_config.name in names or model._meta.app_label in set(
        app_labels(names)
    )


def personal_models(where: str) -> list[Any]:
    """Concrete, managed models with personal data that live in ``where``."""
    return [
        model
        for model in apps.get_models()
        if model._meta.managed
        and not model._meta.proxy
        and has_personal_data(model)
        and lives_in(model, where)
    ]


__all__ = [
    "BOTH",
    "PUBLIC",
    "TENANT",
    "has_personal_data",
    "index_only",
    "lives_in",
    "personal_models",
    "purges",
    "reindexers",
]
