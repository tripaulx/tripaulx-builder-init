"""Throttles key one client by one hashed address, never a shared constant."""

from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.test import RequestFactory, override_settings
import pytest

from tripaulx.core.throttling import AnonRateThrottle, UserRateThrottle, pick_address
from tripaulx.vault.pii.network import ip_key

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("ident", "remote", "expected"),
    [
        ("203.0.113.7", "10.0.0.1", "203.0.113.7"),
        ("203.0.113.7,10.0.0.1", "10.0.0.2", "10.0.0.1"),
        ("forged,198.51.100.4", "10.0.0.2", "198.51.100.4"),
        ("forged,garbage", "10.0.0.2", "10.0.0.2"),
        ("", None, None),
    ],
)
def test_pick_address(ident, remote, expected):
    assert pick_address(ident, remote) == expected


def _ident(**meta: str) -> str:
    request = RequestFactory().get("/", **meta)
    return AnonRateThrottle().get_ident(request)


def _proxies(count: int | None) -> override_settings:
    return override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": count}
    )


def test_clients_behind_one_proxy_get_their_own_bucket():
    with _proxies(1):
        one = _ident(HTTP_X_FORWARDED_FOR="forged, 198.51.100.4")
        two = _ident(HTTP_X_FORWARDED_FOR="198.51.100.5")
    assert one == ip_key("198.51.100.4") and two == ip_key("198.51.100.5")


def test_a_whole_chain_is_never_the_unknown_bucket():
    with _proxies(None):
        ident = _ident(HTTP_X_FORWARDED_FOR="1.2.3.4, 10.0.0.1")
    assert ident == ip_key("10.0.0.1") and ident != "unknown"


def _user_key(schema: str, pk: int) -> str:
    request = RequestFactory().get("/")
    request.user = SimpleNamespace(is_authenticated=True, pk=pk)
    with mock.patch("tripaulx.core.throttling.current_schema", return_value=schema):
        return UserRateThrottle().get_cache_key(request, None)


def test_the_same_user_id_in_two_workspaces_gets_two_buckets():
    # User ids repeat in every schema: the bare id made "user 1" of every
    # workspace share one bucket.
    assert _user_key("acme", 1) != _user_key("globex", 1)
    assert _user_key("acme", 1) == _user_key("acme", 1)
    assert "acme:1" in _user_key("acme", 1)
