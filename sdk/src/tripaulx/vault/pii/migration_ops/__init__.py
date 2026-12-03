"""``RunPython`` operations that move existing rows to encrypted storage.

Used by the data migrations (``RunPython(encrypt_model("users", "User"),
decrypt_model("users", "User"))``) and, through
:mod:`tripaulx.vault.services.personal_data`, by ``encrypt_personal_data``.
Under ``migrate_schemas`` the connection is on the schema being migrated, so
workspace rows get the workspace key and public rows the ``@platform`` key.

- :func:`encrypt_model`: encrypt clear values and fill missing indexes, in
  batches, idempotent; a unique index that would repeat aborts first, with
  ids only (:class:`PersonalDataConflict`).
- :func:`decrypt_model`: the reverse, clear values written back with raw
  ``UPDATE`` (before the reverse ``AlterField`` turns them into ``varchar``).
- :func:`index_only_model`: copy a clear address into its global index and
  empty the column (irreversible; the reverse does nothing).
- :func:`strip_ip_masks`: drop the ``/32`` of ``inet`` columns turned to text.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .index_only import copy_into_index, pending_copies
from .masks import strip_masks
from .reverse import decrypt_rows
from .rows import (
    BATCH,
    count_pending,
    encrypt_rows,
    personal_fields,
    reencrypt_rows,
    reindex_rows,
)
from .unique import PersonalDataConflict, check_unique

__all__ = [
    "BATCH",
    "PersonalDataConflict",
    "check_unique",
    "copy_into_index",
    "count_pending",
    "decrypt_model",
    "decrypt_rows",
    "encrypt_model",
    "encrypt_rows",
    "index_only_model",
    "pending_copies",
    "personal_fields",
    "reencrypt_rows",
    "reindex_rows",
    "strip_ip_masks",
]

RunPythonCode = Callable[[Any, Any], None]


def _flushing(code: RunPythonCode) -> RunPythonCode:
    """Run ``code``, then fire the deferred constraint checks its writes queued.

    Django's foreign keys are ``DEFERRABLE INITIALLY DEFERRED``: an ``UPDATE``
    in a migration queues trigger events, and PostgreSQL then refuses the
    deferred ``CREATE INDEX`` of the same migration ("pending trigger
    events"). ``SET CONSTRAINTS ALL IMMEDIATE`` runs the queued checks now;
    ``DEFERRED`` restores the default for the rest of the transaction.
    """

    def run(apps: Any, schema_editor: Any) -> None:
        code(apps, schema_editor)
        connection = schema_editor.connection
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
                cursor.execute("SET CONSTRAINTS ALL DEFERRED")

    return run


def encrypt_model(app_label: str, model_name: str) -> RunPythonCode:
    """Return the forward ``RunPython`` code for one model."""

    def run(apps: Any, schema_editor: Any) -> None:
        model = apps.get_model(app_label, model_name)
        schema = getattr(schema_editor.connection, "schema_name", "")
        encrypt_rows(model, schema)

    return _flushing(run)


def decrypt_model(app_label: str, model_name: str) -> RunPythonCode:
    """Return the reverse ``RunPython`` code for one model."""

    def run(apps: Any, schema_editor: Any) -> None:
        decrypt_rows(apps.get_model(app_label, model_name), schema_editor.connection)

    return _flushing(run)


def index_only_model(
    app_label: str, model_name: str, source: str = "email", target: str = "email_index"
) -> RunPythonCode:
    """Return ``RunPython`` code that copies ``source`` into its global index."""

    def run(apps: Any, schema_editor: Any) -> None:
        copy_into_index(apps.get_model(app_label, model_name), source, target)

    return _flushing(run)


def strip_ip_masks(app_label: str, model_name: str, column: str) -> RunPythonCode:
    """Return ``RunPython`` code that drops the ``/32`` left by ``inet::text``.

    ``AlterField`` from ``GenericIPAddressField`` to ``PersonalIPField``
    casts the column with ``inet::text``, which appends the mask.
    """

    def run(apps: Any, schema_editor: Any) -> None:
        strip_masks(apps.get_model(app_label, model_name), column, schema_editor)

    return _flushing(run)
