"""BOOTSTRAP_DOMAINS: one workspace on the apex or on its own domain."""

from io import StringIO

from django.core.management import call_command
from django.test import Client
from django_tenants.utils import schema_context
import pytest

from tripaulx.tenants.checks import bootstrap_domains
from tripaulx.tenants.models import Domain
from tripaulx.tenants.services.bootstrap import default_workspace_domains
from tripaulx.tenants.services.domains import workspace_url

from .helpers import RoutingTestCase, routed

PLATFORM = "platform.sdk.test"
APEX = "sdk-apex.test"


def fixed(schema: str, mode: str = "both", **extra: object):
    """Route with the platform on PLATFORM and ``schema`` on the apex."""
    domains = (APEX, f"www.{APEX}")
    options = {"BOOTSTRAP_WORKSPACE": schema, "BOOTSTRAP_DOMAINS": domains}
    return routed(mode, **{"BASE_DOMAIN": PLATFORM, **options, **extra})


class BootstrapDomainsTests(RoutingTestCase):
    def bootstrap(self) -> None:
        with schema_context("public"):
            call_command("bootstrap_workspace", stdout=StringIO())

    def primary(self) -> str:
        with schema_context("public"):
            return self.tenant.domains.get(is_primary=True).domain

    def test_the_first_fixed_domain_becomes_primary(self):
        with fixed(self.tenant.schema_name):
            self.bootstrap()
            assert self.primary() == APEX
            hosts = set(self.tenant.domains.values_list("domain", flat=True))
            assert {APEX, f"www.{APEX}"} <= hosts
            assert workspace_url(None, self.tenant) == f"https://{APEX}"

    def test_no_subdomain_is_created_and_reruns_keep_the_primary(self):
        with fixed(self.tenant.schema_name):
            self.bootstrap()
            self.bootstrap()
            assert self.primary() == APEX
            subdomain = f"{self.tenant.schema_name.replace('_', '-')}.{PLATFORM}"
            assert not Domain.objects.filter(domain=subdomain).exists()

    def test_the_apex_answers_with_the_workspace(self):
        with fixed(self.tenant.schema_name):
            self.bootstrap()
            data = Client(HTTP_HOST=APEX).get("/whoami/").json()
        assert data["schema"] == self.tenant.schema_name


def test_other_workspaces_keep_their_subdomain():
    with fixed("main"):
        assert default_workspace_domains("other") == [f"other.{PLATFORM}"]
        assert default_workspace_domains("main") == [APEX, f"www.{APEX}"]


def test_hosts_are_normalized_and_path_mode_creates_none():
    with fixed("main", BOOTSTRAP_DOMAINS=(" Apex.TEST ", "")):
        assert default_workspace_domains("main") == ["apex.test"]
    with fixed("main", "path"):
        assert default_workspace_domains("main") == []


def test_without_fixed_domains_nothing_changes():
    with routed("both", BOOTSTRAP_WORKSPACE="main"):
        assert default_workspace_domains("main") == ["main.sdk.test"]
        assert bootstrap_domains() == []


@pytest.mark.parametrize("mode", ["subdomain", "path"])
def test_a_mode_that_ignores_them_warns(mode):
    with fixed("main", mode):
        assert [m.id for m in bootstrap_domains()] == ["tripaulx.W004"]


def test_a_domain_of_the_public_schema_is_an_error():
    with fixed("main", BASE_DOMAIN=APEX):
        ids = [m.id for m in bootstrap_domains()]
    assert ids == ["tripaulx.E006", "tripaulx.E006"]


def test_fixed_domains_without_a_bootstrap_workspace_warn():
    with fixed(""):
        assert [m.id for m in bootstrap_domains()] == ["tripaulx.W004"]


def test_the_right_setup_passes_the_checks():
    with fixed("main"):
        assert bootstrap_domains() == []
