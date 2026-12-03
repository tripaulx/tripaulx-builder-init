"""Jobs over the personal data of every schema: backfill, reindex, purge.

Each function works on one schema (``where`` says whether it is the public
schema or a workspace); :func:`.schemas.plan` lists the schemas to visit.
The commands ``encrypt_personal_data``, ``reindex_personal_data`` and
``purge_personal_data`` are thin loops over them. See ``docs/privacy.md``.
"""

from .backfill import check, encrypt, reencrypt
from .purge import purge
from .reindex import reindex
from .schemas import plan, workspace_schemas
from .specs import BOTH, PUBLIC, TENANT, IndexOnly, Purge, Reindex

__all__ = [
    "BOTH",
    "PUBLIC",
    "TENANT",
    "IndexOnly",
    "Purge",
    "Reindex",
    "check",
    "encrypt",
    "plan",
    "purge",
    "reencrypt",
    "reindex",
    "workspace_schemas",
]
