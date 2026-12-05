"""Native CSP: the policy helper and the nonce shared by header and page."""

import re

from django.utils.csp import CSP
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.settings.csp import content_security_policy


def test_base_policy_uses_a_nonce_for_scripts():
    policy = content_security_policy()
    assert policy["script-src"] == [CSP.SELF, CSP.NONCE]
    assert policy["frame-ancestors"] == [CSP.NONE]
    assert CSP.UNSAFE_INLINE not in policy["script-src"]


def test_extra_sources_are_added_once():
    policy = content_security_policy(
        {"img-src": ["https://cdn.example.com", "data:"], "media-src": ["'self'"]}
    )
    assert policy["img-src"] == [CSP.SELF, "data:", "blob:", "https://cdn.example.com"]
    assert policy["media-src"] == ["'self'"]


def test_dev_server_gets_scripts_styles_and_its_websocket():
    policy = content_security_policy(dev_server="http://localhost:5173/")
    assert "http://localhost:5173" in policy["script-src"]
    assert "ws://localhost:5173" in policy["connect-src"]
    assert content_security_policy()["connect-src"] == [CSP.SELF]


def test_the_nonce_a_page_uses_is_the_one_in_the_header(settings, manifest):
    from django.http import HttpResponse
    from django.middleware.csp import ContentSecurityPolicyMiddleware
    from django.template import engines
    from django.test import RequestFactory

    settings.SECURE_CSP = content_security_policy()
    template = engines["django"].from_string(
        '{% load tripaulx_vite %}{% vite_entry "src/islands/listing.tsx" %}'
    )

    def view(request):
        return HttpResponse(template.render({}, request))

    response = ContentSecurityPolicyMiddleware(view)(RequestFactory().get("/"))
    used = re.search(r'nonce="([^"]+)"', response.content.decode()).group(1)
    assert f"'nonce-{used}'" in response["Content-Security-Policy"]


class PolicyTests(TenantTestCase):
    @pytest.fixture(autouse=True)
    def _policy(self, settings):
        settings.SECURE_CSP = content_security_policy()

    def test_every_page_carries_the_policy(self):
        header = self.tenant_client().get("/about/")["Content-Security-Policy"]
        # No nonce was used on this page, so Django leaves it out.
        assert "script-src 'self';" in header
        assert "frame-ancestors 'none'" in header
