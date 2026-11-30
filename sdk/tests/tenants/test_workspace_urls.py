"""The address of a workspace in each routing mode, and what gets created."""

from django.test import RequestFactory
import pytest

from tripaulx.tenants.models import Domain, Workspace
from tripaulx.tenants.services import bootstrap
from tripaulx.tenants.services.domains import (
    public_domains,
    workspace_url,
    workspace_url_template,
)
from tripaulx.tenants.services.provisioning import provision_workspace

from .helpers import routed

pytestmark = pytest.mark.django_db


def _request(host: str = "sdk.test:8000"):
    return RequestFactory().get("/", HTTP_HOST=host)


def _workspace(slug: str = "acme_co") -> Workspace:
    """Create a workspace row without a schema: enough for its address."""
    workspace = Workspace(schema_name=slug, name="Acme Co")
    workspace.auto_create_schema = False
    workspace.save()
    return workspace


def test_every_workspace_gets_its_own_public_id(public_schema):
    first, second = _workspace("acme_co"), _workspace("acme_two")
    assert first.public_id != second.public_id
    assert Workspace.objects.get(pk=first.pk).public_id == first.public_id


def test_subdomain_mode_uses_the_slug(public_schema):
    workspace = _workspace()
    assert workspace_url(_request(), workspace) == "http://acme-co.sdk.test:8000"
    assert workspace_url_template(_request()) == "http://{subdomain}.sdk.test:8000"


def test_path_mode_uses_the_public_id_on_the_app_host(public_schema):
    workspace = _workspace()
    with routed("path"):
        assert workspace_url(_request(), workspace) == (
            f"http://sdk.test:8000/w/{workspace.public_id}"
        )
        assert workspace_url_template(_request()) == "http://sdk.test:8000/w/{id}"
    with routed("path", APP_HOST="app.sdk.test"):
        assert workspace_url(_request(), workspace) == (
            f"http://app.sdk.test:8000/w/{workspace.public_id}"
        )


def test_both_mode_prefers_the_domain_of_the_workspace(public_schema):
    plain, own = _workspace("acme_co"), _workspace("acme_two")
    bootstrap.ensure_domain("clinic.example.com", own, primary=True)
    with routed("both"):
        assert workspace_url(_request(), own) == "http://clinic.example.com:8000"
        assert workspace_url(_request(), plain) == (
            f"http://sdk.test:8000/w/{plain.public_id}"
        )


def test_app_host_is_served_by_the_public_schema():
    with routed("path", APP_HOST="app.sdk.test"):
        assert public_domains() == ["sdk.test", "www.sdk.test", "app.sdk.test"]


def test_path_mode_creates_no_domain(public_schema):
    with routed("path"):
        workspace, _result = provision_workspace("Acme Co", "acme_co")
    assert not Domain.objects.filter(tenant=workspace).exists()
    assert workspace.public_id


def test_both_mode_still_creates_the_domain(public_schema):
    with routed("both"):
        workspace, _result = provision_workspace("Acme Co", "acme_co")
    assert Domain.objects.get(tenant=workspace).domain == "acme-co.sdk.test"
