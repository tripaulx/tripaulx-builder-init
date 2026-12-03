"""Seal what an agent run carries through the task queue.

With a database queue (``django-tasks-db``) the arguments and the return
value of a task sit as JSON in a public-schema table, shared by every
workspace. The input, the context, the overlay and the result are personal
text: they travel encrypted with the workspace key, bound to this use
(:data:`INPUT`, :data:`RESULT`), so the queue row holds no clear content.

A value that is not sealed passes through :func:`unseal` and
:func:`open_body` as it is: a task enqueued by the previous release, or a
test double.
"""

from __future__ import annotations

import json
from typing import Any

from tripaulx.vault.services import cipher

INPUT = "tpsdk_ai.run_agent|input"
RESULT = "tpsdk_ai.run_agent|result"
SEALED = "sealed"


def seal(text: str, schema: str, context: str = INPUT) -> str:
    """Encrypt ``text`` for ``schema`` (an empty text stays empty)."""
    return cipher.encrypt(text, schema=schema, context=context) if text else text


def unseal(text: str, schema: str, context: str = INPUT) -> str:
    """Decrypt a sealed ``text``; a clear one comes back unchanged."""
    if cipher.is_bound(text):
        return cipher.decrypt(text, schema=schema, context=context)
    return text


def seal_body(body: dict[str, Any], schema: str) -> dict[str, str]:
    """Return the task's return value: the JSON body, sealed."""
    return {SEALED: seal(json.dumps(body), schema, RESULT)}


def open_body(value: Any, schema: str) -> Any:
    """Return the body a task returned (opened if sealed)."""
    if isinstance(value, dict) and set(value) == {SEALED}:
        return json.loads(unseal(value[SEALED], schema, RESULT))
    return value
