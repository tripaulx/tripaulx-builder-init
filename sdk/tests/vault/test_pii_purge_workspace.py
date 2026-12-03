"""``purge_personal_data`` in a workspace: devices, invitations, outside addresses."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from tripaulx.accounts.models import Invitation, TrustedDevice
from tripaulx.backlog.models import NoticeEmail
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.services import personal_data

NOW = timezone.now()


def _ago(days: int) -> object:
    return NOW - timedelta(days=days)


class WorkspacePurgeTests(TenantTestCase):
    def setUp(self):
        super().setUp()
        user = self.make_user()
        self.devices = {}
        for name, expires in (("old", _ago(40)), ("recent", _ago(10))):
            self.devices[name] = TrustedDevice.objects.create(
                user=user,
                token_hash=name.ljust(64, "x"),
                device_label=f"{name} phone",
                ip_address="203.0.113.5",
                expires_at=expires,
            )
        off = TrustedDevice.objects.create(
            user=user, token_hash="off".ljust(64, "x"), expires_at=NOW + timedelta(1)
        )
        TrustedDevice.all_objects.filter(pk=off.pk).update(
            is_active=False, updated_at=_ago(31)
        )
        self.accepted = self._invitation("accepted@example.com", accepted_at=_ago(91))
        self.pending = self._invitation("pending@example.com")
        self.notice = NoticeEmail.objects.create(email="out@example.org")
        NoticeEmail.objects.filter(pk=self.notice.pk).update(created_at=_ago(31))
        NoticeEmail.objects.create(email="fresh@example.org")

    def _invitation(self, email: str, **extra: object) -> Invitation:
        return Invitation.objects.create(
            email=email,
            token_hash=email.ljust(64, "x"),
            expires_at=NOW + timedelta(days=1),
            **extra,
        )

    def _purge(self, dry_run: bool = False) -> dict[str, int]:
        schema = self.tenant.schema_name
        return personal_data.purge(
            schema, personal_data.TENANT, now=NOW, dry_run=dry_run
        )

    def test_dry_run_only_counts(self):
        counts = self._purge(dry_run=True)
        assert counts == {
            "accounts.trusted_devices": 2,
            "accounts.invitations": 1,
            "backlog.pending_notice_emails": 1,
        }
        assert TrustedDevice.all_objects.count() == 3
        assert Invitation.all_objects.count() == 2

    def test_purge_deletes_rows_past_their_retention(self):
        self._purge()
        assert list(TrustedDevice.all_objects.all()) == [self.devices["recent"]]
        assert list(Invitation.all_objects.all()) == [self.pending]
        assert [row.email for row in NoticeEmail.objects.all()] == ["fresh@example.org"]
        assert self._purge() == {}

    def test_the_command_reports_per_schema(self):
        out = StringIO()
        schema = self.tenant.schema_name
        call_command("purge_personal_data", "--schema", schema, stdout=out)
        assert f"{schema}: accounts.trusted_devices: 2" in out.getvalue()
        assert "4 row(s) purged." in out.getvalue()
