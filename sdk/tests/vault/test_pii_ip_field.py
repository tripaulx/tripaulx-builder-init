"""``PersonalIPField``: encrypted at rest, clear and normalized in Python."""

from django.db import connection
import pytest

from tests.pii_helpers import assert_encrypted, raw_value
from tripaulx.tenants.models import WorkspaceEvent

pytestmark = pytest.mark.django_db


def test_an_address_is_encrypted_and_read_back_normalized(public_schema):
    event = WorkspaceEvent.objects.create(
        workspace_schema="x", action="x", ip_address="2001:DB8::0:1"
    )
    assert_encrypted(WorkspaceEvent, event.pk, "ip_address")
    assert WorkspaceEvent.objects.get().ip_address == "2001:db8::1"


def test_no_address_is_null(public_schema):
    event = WorkspaceEvent.objects.create(workspace_schema="x", action="x")
    assert raw_value(WorkspaceEvent, event.pk, "ip_address") is None
    assert WorkspaceEvent.objects.get().ip_address is None


def test_a_legacy_inet_text_value_is_read_without_its_mask(public_schema):
    event = WorkspaceEvent.objects.create(workspace_schema="x", action="x")
    WorkspaceEvent.objects.filter(pk=event.pk).update(ip_address=None)
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {WorkspaceEvent._meta.db_table} SET ip_address = %s WHERE id = %s",
            ["203.0.113.7/32", event.pk],
        )
    assert WorkspaceEvent.objects.get().ip_address == "203.0.113.7"
