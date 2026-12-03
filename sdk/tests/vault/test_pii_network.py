"""IP addresses: validated, encrypted at rest, hashed in cache keys."""

from django.test import RequestFactory
from django.test.utils import override_settings

from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.vault.pii.network import clean_ip, client_ip, ip_key


def test_addresses_are_validated_and_normalized():
    assert clean_ip(" 203.0.113.7/32 ") == "203.0.113.7"
    assert clean_ip("2001:DB8:0:0::1") == "2001:db8::1"
    assert clean_ip("::ffff:203.0.113.7") == "203.0.113.7"
    assert clean_ip("fe80::1%eth0") == "fe80::1"
    for junk in ("", None, "not-an-ip", "999.1.1.1"):
        assert clean_ip(junk) is None


def test_a_forged_forwarded_header_is_not_an_address():
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="10.0.0.1, <script>")
    assert client_ip(request) is None


def test_the_client_cannot_pick_its_address():
    """The proxy appends the real address; what the client wrote comes first."""
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.7")
    assert client_ip(request) == "203.0.113.7"


@override_settings(REST_FRAMEWORK={"NUM_PROXIES": 2})
def test_two_proxies_take_the_second_hop_from_the_end():
    from rest_framework.settings import api_settings

    api_settings.reload()
    try:
        header = "1.2.3.4, 203.0.113.7, 10.0.0.2"
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=header)
        assert client_ip(request) == "203.0.113.7"
    finally:
        api_settings.reload()


@override_settings(REST_FRAMEWORK={"NUM_PROXIES": 0})
def test_no_proxy_uses_the_socket_address():
    from rest_framework.settings import api_settings

    api_settings.reload()
    try:
        request = RequestFactory().get(
            "/", HTTP_X_FORWARDED_FOR="1.2.3.4", REMOTE_ADDR="198.51.100.9"
        )
        assert client_ip(request) == "198.51.100.9"
    finally:
        api_settings.reload()


def test_cache_keys_hold_a_hash_never_the_address():
    key = ip_key("203.0.113.7")
    assert len(key) == 32 and "203" not in key
    assert key == ip_key("203.0.113.7/32") != ip_key("203.0.113.8")
    assert ip_key(None) == "unknown"


@override_settings(TRIPAULX={"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"})
def test_throttles_identify_clients_by_the_hash():
    request = RequestFactory().get("/", REMOTE_ADDR="203.0.113.7")
    assert ScopedRateThrottle().get_ident(request) == ip_key("203.0.113.7")
