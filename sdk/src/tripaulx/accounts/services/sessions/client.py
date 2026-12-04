"""Who is calling: the client facts a session records.

Web views build :class:`ClientInfo` from the request (``client_of``); the
route decides the kind, so a web route always records ``web``. A native route
(``/api/native/v1/``) reads its headers with :func:`native_client` and leaves
the result on the request (:func:`mark`); the services read it from there
without any change to their signatures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
from typing import Any
import unicodedata
from urllib.parse import unquote

from tripaulx.vault.pii import index as pii_index
from tripaulx.vault.pii.network import client_ip
from tripaulx.vault.pii.normalize import normalize_installation

from ...models.auth_session import NATIVE, WEB, ClientKind
from ..errors import InstallationRequired

#: Request attribute where a non-web route leaves its ``ClientInfo``.
ATTRIBUTE = "_tpsdk_client"
USER_AGENT_MAX = 255
DEVICE_NAME_MAX = 120
APP_VERSION_MAX = 40
#: Longest proof headers read (an App Attest assertion is about 200 bytes;
#: a Play Integrity token a few kilobytes).
PROOF_HEADER_MAX = 8192
PLATFORMS = {"ios": ClientKind.IOS, "android": ClientKind.ANDROID}


@dataclass(frozen=True)
class ClientInfo:
    """The client facts of one request (personal data: never logged).

    ``installation`` is the blind index of the installation id in the
    current schema's scope; ``installation_id`` the normalized id itself,
    kept in memory only (central rows index it in the platform scope).
    """

    client_kind: str = ClientKind.WEB
    installation: str = ""
    ip: str | None = None
    user_agent: str = ""
    app_version: str = ""
    device_name: str = ""
    installation_id: str = field(default="", repr=False)
    # Raw proof headers of a native request, read by the services that use
    # them: X-Attestation (sign-in), X-Device-Key (sign-in), X-Device-Proof
    # (refresh).
    attestation: str = field(default="", repr=False)
    device_key: str = field(default="", repr=False)
    device_proof: str = field(default="", repr=False)

    @property
    def channel(self) -> str:
        """``web`` or ``native``."""
        return WEB if self.client_kind == ClientKind.WEB else NATIVE

    def installations(self) -> list[str]:
        """Every index this installation may be stored under here.

        On the public schema that includes the indexes of the previous
        global peppers, so a rotation does not sign the native apps out.
        """
        found = pii_index.candidates(self.installation_id, "installation")
        return list(dict.fromkeys([self.installation, *found]))

    def owns(self, installation: str) -> bool:
        """Whether a stored ``installation`` index is this client's."""
        if installation == self.installation:
            return True
        return bool(installation) and installation in self.installations()


def _agent(request: Any) -> str:
    """Return the request's user agent, cut to the stored length."""
    return (request.META.get("HTTP_USER_AGENT", "") or "")[:USER_AGENT_MAX]


def web_client(request: Any) -> ClientInfo:
    """Return the ``ClientInfo`` of a browser request."""
    if request is None:
        return ClientInfo()
    return ClientInfo(ip=client_ip(request), user_agent=_agent(request))


def _printable(text: str, limit: int) -> str:
    """Drop control and format characters, trim, and cut to ``limit``."""
    kept = "".join(c for c in text if not unicodedata.category(c).startswith("C"))
    return kept.strip()[:limit]


def native_client(request: Any) -> ClientInfo:
    """Return the ``ClientInfo`` of a native request, from its headers.

    Raises :class:`InstallationRequired` without a valid ``X-Installation-Id``.
    ``X-Device-Name`` is percent-encoded UTF-8.
    """
    headers = request.headers
    installation_id = normalize_installation(headers.get("X-Installation-Id", ""))
    if not installation_id:
        raise InstallationRequired()
    platform = str(headers.get("X-Client-Platform", "")).strip().lower()
    name = unquote(str(headers.get("X-Device-Name", "")), errors="replace")
    version = str(headers.get("X-Client-Version", ""))
    return ClientInfo(
        client_kind=PLATFORMS.get(platform, ClientKind.UNKNOWN),
        installation=pii_index.index(installation_id, "installation"),
        ip=client_ip(request),
        user_agent=_agent(request),
        app_version=_printable(version, APP_VERSION_MAX),
        device_name=_printable(name, DEVICE_NAME_MAX),
        installation_id=installation_id,
        attestation=_header(headers, "X-Attestation"),
        device_key=_header(headers, "X-Device-Key"),
        device_proof=_header(headers, "X-Device-Proof"),
    )


def _header(headers: Any, name: str) -> str:
    """Return a proof header, stripped; an oversized one counts as absent."""
    value = str(headers.get(name, "")).strip()
    return value if len(value) <= PROOF_HEADER_MAX else ""


def mark(request: Any, client: ClientInfo) -> None:
    """Leave ``client`` on the request (the Django one under a DRF request)."""
    setattr(getattr(request, "_request", request), ATTRIBUTE, client)


def client_of(request: Any) -> ClientInfo:
    """Return the client of ``request``: the one a route set, else the web."""
    found = getattr(request, ATTRIBUTE, None) if request is not None else None
    return found if isinstance(found, ClientInfo) else web_client(request)


def is_native(request: Any) -> bool:
    """Whether ``request`` came through a native route."""
    found = getattr(request, ATTRIBUTE, None) if request is not None else None
    return isinstance(found, ClientInfo) and found.channel == NATIVE


def ip_hint(address: str | None) -> str:
    """Mask an address for display: ``203.0.113.x``, an IPv6 ``/48``."""
    if not address:
        return ""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return ""
    if parsed.version == 4:
        return ".".join(str(parsed).split(".")[:3] + ["x"])
    return str(ipaddress.ip_network(f"{parsed}/48", strict=False))
