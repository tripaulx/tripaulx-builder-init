"""The audit trail is encrypted at rest and readable by platform staff."""

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory
import pytest

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.central.services.emails import email_index
from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit

pytestmark = pytest.mark.django_db

ANA = "ana@example.com"


def _record() -> WorkspaceEvent:
    request = RequestFactory().get("/", REMOTE_ADDR="203.0.113.7")
    event = audit.record(
        "partner.seat_granted",
        schema="acme_co",
        actor_email=ANA,
        request=request,
        email="bob@example.com",
        role="admin",
    )
    assert event is not None
    return event


def _staff_view(query: str = "") -> str:
    request = RequestFactory().get(f"/admin/tpsdk_tenants/workspaceevent/{query}")
    request.user = get_user_model()(is_superuser=True, is_staff=True, is_active=True)
    response = admin.site._registry[WorkspaceEvent].changelist_view(request)
    return response.render().content.decode()


def test_actor_detail_and_ip_are_ciphertexts_at_rest(public_schema):
    event = _record()
    assert_encrypted(WorkspaceEvent, event.pk, "actor_email", "detail", "ip_address")
    assert_absent(WorkspaceEvent, "ana", "bob", "203.0.113.7")
    assert event.actor_email_index == email_index(ANA)


def test_the_trail_reads_in_clear(public_schema):
    _record()
    event = WorkspaceEvent.objects.get()
    assert (event.actor_email, event.ip_address) == (ANA, "203.0.113.7")
    assert event.detail == {"email": "bob@example.com", "role": "admin"}


def test_one_person_s_trail_is_found_by_the_exact_address(public_schema):
    _record()
    audit.record("x", schema="acme_co", actor_email="carl@example.com")
    found = WorkspaceEvent.objects.filter(actor_email="ANA@Example.com")
    assert [event.action for event in found] == ["partner.seat_granted"]


def test_staff_read_the_trail_in_the_admin(public_schema):
    _record()
    page = _staff_view()
    assert ANA in page and "203.0.113.7" in page
    assert ANA in _staff_view(f"?q={ANA.upper()}")
    assert ANA not in _staff_view("?q=ana")
