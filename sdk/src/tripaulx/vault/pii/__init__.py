"""Personal data encrypted at rest: normalization, indexes, fields, admin.

The primitives every SDK app and project uses for personal data (e-mails,
names, document numbers, birth dates, IPs, user agents, free text):

- :mod:`.normalize`: the strict forms that blind indexes hash;
- :mod:`.peppers`: the global index pepper of the environment;
- :mod:`.scope`: workspace keys inside a workspace, ``@platform`` in public;
- :mod:`.index`: ``index(value, purpose, scope)`` and its lookup candidates;
- :mod:`.fields`: ``PersonalTextField`` and friends, ``BlindIndexField``;
- :mod:`.network`: IP validation and hashed cache keys;
- :mod:`.lookups`, :mod:`.validators`, :mod:`.admin`, :mod:`.migration_ops`.

Names are re-exported lazily: settings may import :mod:`.peppers` before
the app registry is ready. See ``docs/privacy.md``.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS = {
    "normalize_email": ".normalize",
    "normalize_name": ".normalize",
    "normalize_tax_id": ".normalize",
    "email_domain": ".normalize",
    "PLATFORM": ".scope",
    "resolve": ".scope",
    "index": ".index",
    "candidates": ".index",
    "encrypt": ".crypto",
    "decrypt": ".crypto",
    "generate_pepper": ".peppers",
    "validate_index_pepper": ".peppers",
    "clean_ip": ".network",
    "client_ip": ".network",
    "ip_key": ".network",
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    """Import the module that defines ``name`` on first use."""
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(name)
    return getattr(import_module(module, __name__), name)
