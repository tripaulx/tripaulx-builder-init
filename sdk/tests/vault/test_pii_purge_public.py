"""``purge_personal_data`` in the public schema: central rows and the audit trail."""

from datetime import timedelta

from django.conf import settings
from django.test import override_settings
from django.utils import timezone
import pytest

from tests.pii_helpers import raw_value
from tripaulx.central.models import (
    CentralCode,
    CentralDevice,
    CentralSession,
    EntryPass,
)
from tripaulx.central.services.emails import email_index
from tripaulx.tenants.models import WorkspaceEvent
from tripaulx.tenants.services import audit
from tripaulx.vault.pii.migration_ops import count_pending, reindex_rows
from tripaulx.vault.services import personal_data

pytestmark = pytest.mark.django_db

NOW = timezone.now()
ANA = "ana@example.com"


def _ago(days: float) -> object:
    return NOW - timedelta(days=days)


def _central_rows() -> None:
    for n, expires in enumerate((_ago(2), NOW + timedelta(hours=1))):
        CentralCode.objects.create(code_hash=f"{n}" * 64, expires_at=expires)
        CentralSession.objects.create(token_hash=f"{n}" * 64, expires_at=expires)
        CentralDevice.objects.create(token_hash=f"{n}" * 64, expires_at=expires)
        EntryPass.objects.create(
            token_hash=f"{n}" * 64,
            target_schema="acme",
            user_id="1",
            expires_at=expires,
        )


def _event(days: int) -> WorkspaceEvent:
    event = audit.record("test.event", schema="acme", actor_email=ANA, owner=ANA)
    event.ip_address = "203.0.113.7"
    event.save()
    WorkspaceEvent.objects.filter(pk=event.pk).update(created_at=_ago(days))
    return event


def _purge(**options: object) -> dict[str, int]:
    return personal_data.purge("public", personal_data.PUBLIC, now=NOW, **options)


def test_expired_central_rows_are_deleted(public_schema):
    _central_rows()
    assert _purge(dry_run=True) == {
        "central.codes": 1,
        "central.sessions": 1,
        "central.devices": 1,
        "central.passes": 1,
    }
    _purge()
    for model in (CentralCode, CentralSession, CentralDevice, EntryPass):
        assert model.objects.count() == 1
        assert model.objects.get().expires_at > NOW


def test_central_retention_keeps_expired_sessions_for_its_days(public_schema):
    _central_rows()
    tripaulx = {**settings.TRIPAULX, "CENTRAL_RETENTION_DAYS": 3}
    with override_settings(TRIPAULX=tripaulx):
        counts = _purge()
    assert "central.sessions" not in counts and "central.devices" not in counts
    assert CentralSession.objects.count() == 2


def test_audit_ips_are_emptied_after_their_days_and_events_stay(public_schema):
    old, recent = _event(181), _event(10)
    assert _purge() == {"tenants.audit_ips": 1}
    assert raw_value(WorkspaceEvent, old.pk, "ip_address") is None
    assert WorkspaceEvent.objects.get(pk=recent.pk).ip_address == "203.0.113.7"
    assert WorkspaceEvent.objects.get(pk=old.pk).actor_email == ANA


def test_audit_actor_retention_keeps_the_index_only(public_schema):
    old, recent = _event(40), _event(10)
    tripaulx = {**settings.TRIPAULX, "AUDIT_ACTOR_RETENTION_DAYS": 30}
    with override_settings(TRIPAULX=tripaulx):
        assert _purge()["tenants.audit_actors"] == 1
        assert _purge() == {}
    event = WorkspaceEvent.objects.get(pk=old.pk)
    assert (event.actor_email, event.detail) == ("", {})
    assert event.actor_email_index == email_index(ANA)
    assert WorkspaceEvent.objects.get(pk=recent.pk).detail == {"owner": ANA}


def test_a_purged_actor_index_survives_the_check_and_a_reindex(public_schema):
    old = _event(40)
    tripaulx = {**settings.TRIPAULX, "AUDIT_ACTOR_RETENTION_DAYS": 30}
    with override_settings(TRIPAULX=tripaulx):
        _purge()
    assert count_pending(WorkspaceEvent) == {"clear": 0, "unindexed": 0, "stale": 0}
    assert reindex_rows(WorkspaceEvent) == 0
    assert WorkspaceEvent.objects.get(pk=old.pk).actor_email_index == email_index(ANA)
