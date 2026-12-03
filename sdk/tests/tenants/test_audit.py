"""The audit trail of a workspace: appended, attributed, never edited."""

from django.contrib import admin
from django.db import connection
from django.test import RequestFactory
import pytest

from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit
from tripaulx.tenants.services.provisioning import provision_workspace

pytestmark = pytest.mark.django_db


def test_creating_a_workspace_is_recorded(public_schema):
    provision_workspace("Acme Co", "acme_co")
    event = WorkspaceEvent.objects.get()
    assert (event.action, event.workspace_schema) == ("workspace.created", "acme_co")
    assert event.workspace.schema_name == "acme_co"
    assert event.detail == {"name": "Acme Co"}


def test_event_keeps_who_did_it_and_from_where(public_schema):
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="10.0.0.9, 203.0.113.7")
    audit.record(
        "partner.seat_granted",
        schema="acme_co",
        actor_email="ana@example.com",
        actor_schema="office",
        request=request,
        role="admin",
    )
    event = WorkspaceEvent.objects.get()
    assert (event.actor_email, event.actor_schema) == ("ana@example.com", "office")
    assert event.ip_address == "203.0.113.7"
    assert event.detail == {"role": "admin"}


def test_actor_schema_defaults_to_the_connection(public_schema):
    audit.record("x", schema="acme_co")
    assert WorkspaceEvent.objects.get().actor_schema == connection.schema_name


def test_trail_outlives_the_workspace(public_schema):
    audit.record("x", schema="gone_workspace")
    event = WorkspaceEvent.objects.get()
    assert event.workspace is None and event.workspace_schema == "gone_workspace"
    assert list(audit.events("gone_workspace")) == [event]


def test_admin_is_read_only(public_schema):
    model_admin = admin.site._registry[WorkspaceEvent]
    request = RequestFactory().get("/")
    from django.contrib.auth import get_user_model

    request.user = get_user_model()(is_superuser=True, is_staff=True, is_active=True)
    assert model_admin.has_view_permission(request)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_delete_permission(request)
