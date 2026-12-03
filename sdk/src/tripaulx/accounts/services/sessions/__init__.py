"""Sessions: one per signed-in device, each a family of refresh tokens.

- :mod:`.issue`: open a session, build its tokens (``sid``, ``gen``);
- :mod:`.refresh`: rotation, the grace window and reuse detection;
- :mod:`.reuse`: which generations a session honors, reporting a reuse;
- :mod:`.revoke` and :mod:`.logout`: ending sessions;
- :mod:`.state`: the per-request check that kills revoked access tokens;
- :mod:`.legacy`: tokens issued before sessions existed;
- :mod:`.client`: what a session records about the client.

See ``docs/accounts.md`` (Sessions).
"""

from .client import ClientInfo, client_of, ip_hint, is_native, mark, native_client
from .issue import build_access, build_refresh, open_session, pair
from .legacy import accepted as legacy_accepted
from .logout import family, logout, logout_everywhere, logout_native, sid_of
from .refresh import refresh
from .revoke import (
    active,
    legacy_remaining,
    listed,
    revoke,
    revoke_all,
    revoke_one,
    revoke_others,
)
from .rotation import rotate_current
from .state import is_active

__all__ = [
    "ClientInfo",
    "active",
    "build_access",
    "build_refresh",
    "client_of",
    "family",
    "ip_hint",
    "is_active",
    "is_native",
    "legacy_accepted",
    "legacy_remaining",
    "listed",
    "logout",
    "logout_everywhere",
    "logout_native",
    "mark",
    "native_client",
    "open_session",
    "pair",
    "refresh",
    "revoke",
    "revoke_all",
    "revoke_one",
    "revoke_others",
    "rotate_current",
    "sid_of",
]
