"""Bind an entry pass to the browser that asked for it (web, cookie mode).

The pass travels in a JSON body. With the sessions in ``HttpOnly`` cookies a
script injected in the central page cannot read them, yet it could still ask
for a pass and redeem it from another machine, receiving a fresh refresh token
there. So when a web route mints a pass in cookie mode, the browser also gets
a random nonce in an ``HttpOnly``, ``SameSite=Strict`` cookie that reaches the
workspace, and the pass keeps the nonce's SHA-256. Redeeming it takes the same
cookie: the pass only works in the browser it was issued to. Once the browser
holds the cookie, its nonce serves every later pass, parallel ones included.
The first passes of a browser must be minted one at a time: two at once would
each mint a nonce, and the last ``Set-Cookie`` wins.

The cookie value is ``<nonce>.<mac>``, the MAC binding the nonce to whoever
minted (the central session, or the staff account). The server only reuses a
value it issued to that same owner: a script cannot plant a value it knows
(``document.cookie``) and have the next pass bound to it, nor reuse a value
from the attacker's own browser.

Not bound, by design (the pass redeems as before):

- body mode (neither ``CENTRAL_SESSION_COOKIE`` nor ``REFRESH_COOKIE``): a
  script reads the session token itself anyway;
- a workspace the cookie cannot reach: by subdomain, a custom domain or a
  central host outside ``BASE_DOMAIN`` (or a single-label one, such as
  ``localhost``); by path, a workspace on another hostname.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import secrets
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.http.request import split_domain_port
from django.utils.crypto import constant_time_compare, salted_hmac

from tripaulx.accounts.conf import app_settings as accounts_settings
from tripaulx.accounts.services.sessions import is_native
from tripaulx.tenants.conf import app_settings as tenants_settings
from tripaulx.tenants.services import routing

from ..conf import app_settings

#: Request attribute holding the cookie to set on the answer.
PENDING = "_tpsdk_pass_bind"
#: Longest cookie value read back (43 of nonce, a dot and 64 of MAC).
MAX_VALUE = 128
SALT = "tripaulx.central.pass_binding"


@dataclass(frozen=True)
class Pending:
    """The cookie value a response must carry, and its ``Domain``."""

    value: str
    domain: str | None


def enabled() -> bool:
    """Whether the browser cookie mode is on (central session or refresh)."""
    return bool(app_settings.CENTRAL_SESSION_COOKIE or accounts_settings.REFRESH_COOKIE)


def digest(value: str) -> str:
    """Return the SHA-256 (hex) of a cookie value."""
    return hashlib.sha256(value.encode()).hexdigest()


def _mac(owner: str, nonce: str) -> str:
    """Return the MAC that ties ``nonce`` to ``owner`` (``SECRET_KEY``)."""
    return salted_hmac(SALT, f"{owner}:{nonce}", algorithm="sha256").hexdigest()


def _issued_to(owner: str, value: str) -> bool:
    """Whether ``value`` is a cookie this server issued to ``owner``."""
    nonce, _dot, mac = value.partition(".")
    return bool(nonce and mac) and constant_time_compare(mac, _mac(owner, nonce))


def _under(host: str, base: str) -> bool:
    """Whether ``host`` is ``base`` or one of its subdomains."""
    return host == base or host.endswith(f".{base}")


def reach(request: HttpRequest, base_url: str) -> tuple[bool, str | None]:
    """Return whether a cookie set here reaches ``base_url``, and its ``Domain``.

    By path the cookie is host-only; otherwise its domain is ``BASE_DOMAIN``.
    """
    target = (urlsplit(base_url).hostname or "").lower()
    here = split_domain_port(request.get_host())[0].lower()
    if routing.mode() == routing.PATH:
        return target == here, None
    base = str(tenants_settings.BASE_DOMAIN).lower()
    if "." not in base:
        return False, None
    return _under(target, base) and _under(here, base), base


def _current(request: HttpRequest) -> str:
    """Return the value of the request's cookie, or ``""``."""
    value = str(request.COOKIES.get(app_settings.CENTRAL_PASS_BIND_COOKIE_NAME, ""))
    return value if 0 < len(value) <= MAX_VALUE else ""


def bind(request: HttpRequest, base_url: str, owner: str) -> str:
    """Return the ``bind_hash`` of a pass for the workspace at ``base_url``.

    ``""`` when the pass stays unbound. Otherwise the cookie (the one this
    server already issued to ``owner`` in this browser, or a new one) waits
    on the request for :func:`attach`.
    """
    if not enabled() or is_native(request):
        return ""
    reachable, domain = reach(request, base_url)
    if not reachable:
        return ""
    value = _current(request)
    if not _issued_to(owner, value):
        nonce = secrets.token_urlsafe(32)
        value = f"{nonce}.{_mac(owner, nonce)}"
    setattr(request, PENDING, Pending(value, domain))
    return digest(value)


def attach(request: Any, response: HttpResponse) -> None:
    """Set the cookie that :func:`bind` left on the request, if any."""
    pending = getattr(request, PENDING, None)
    if not isinstance(pending, Pending):
        return
    response.set_cookie(
        app_settings.CENTRAL_PASS_BIND_COOKIE_NAME,
        pending.value,
        max_age=int(app_settings.CENTRAL_SESSION_SECONDS),
        httponly=True,
        secure=request.is_secure() or not settings.DEBUG,
        samesite="Strict",
        path="/",
        domain=pending.domain,
    )


def matches(request: HttpRequest, bind_hash: str) -> bool:
    """Whether the request's cookie is the one a pass was bound to.

    An unbound pass (empty ``bind_hash``) matches any request.
    """
    if not bind_hash:
        return True
    value = _current(request)
    return bool(value) and hmac.compare_digest(digest(value), bind_hash)
