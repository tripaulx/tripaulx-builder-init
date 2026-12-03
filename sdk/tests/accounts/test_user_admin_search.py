"""User admin: exact search through the index, no sort or log of e-mails."""

from django.contrib.admin.models import LogEntry
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from tripaulx.accounts.admin import TripaulxUserAdmin

from .helpers import AccountsTestCase


class UserAdminTests(AccountsTestCase):
    def setUp(self):
        self.admin = TripaulxUserAdmin(get_user_model(), AdminSite())
        self.staff = self.make_user("staff@example.com", is_staff=True)
        self.request = RequestFactory().get("/admin/")
        self.request.user = self.staff
        self.ana = self.make_user("Ana@Example.com", tax_id="529.982.247-25")

    def search(self, term):
        queryset = get_user_model().objects.all()
        found, _dup = self.admin.get_search_results(self.request, queryset, term)
        return list(found)

    def test_exact_e_mail_or_tax_id_finds_the_user(self):
        assert self.search("ana@EXAMPLE.com") == [self.ana]
        assert self.search("529.982.247-25") == [self.ana]
        assert len(self.search("")) == 2

    def test_partial_terms_find_nothing(self):
        assert self.search("ana") == [] and self.search("example.com") == []

    def test_search_box_is_shown_but_personal_columns_do_not_sort(self):
        assert "email" in self.admin.get_search_fields(self.request)
        assert "email" not in self.admin.get_sortable_by(self.request)
        assert "role" in self.admin.get_sortable_by(self.request)

    def test_admin_log_never_holds_the_e_mail(self):
        self.admin.log_change(self.request, self.ana, "changed")
        self.admin.log_addition(self.request, self.ana, "added")
        self.admin.log_deletions(self.request, get_user_model().objects.all())
        reprs = set(LogEntry.objects.values_list("object_repr", flat=True))
        assert reprs == {f"user #{self.ana.pk}", f"user #{self.staff.pk}"}


class SecurityAdminSearchTests(AccountsTestCase):
    def test_records_are_found_by_the_exact_user_e_mail(self):
        from tripaulx.accounts.admin import TrustedDeviceAdmin
        from tripaulx.accounts.models import TrustedDevice

        ana = self.make_user("Ana@Example.com")
        device = TrustedDevice.objects.create(
            user=ana,
            token_hash="x" * 64,
            device_label="Laptop",
            expires_at="2999-01-01T00:00Z",
        )
        admin = TrustedDeviceAdmin(TrustedDevice, AdminSite())
        request = RequestFactory().get("/admin/")
        request.user = ana
        queryset = TrustedDevice.objects.all()
        found, _dup = admin.get_search_results(request, queryset, "ana@example.com")
        assert list(found) == [device]
        # The label is encrypted personal data: it is no longer searched.
        for term in ("ana", "Lap"):
            found, _dup = admin.get_search_results(request, queryset, term)
            assert list(found) == []
