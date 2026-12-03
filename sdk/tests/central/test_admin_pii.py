"""Central admin: rows found by the exact address through the global index."""

from django.contrib import admin
from django.test import RequestFactory
from django_tenants.utils import schema_context

from tripaulx.central.models import EmailProof

from .helpers import EMAIL, CentralTestCase


class CentralAdminSearchTests(CentralTestCase):
    def _search(self, term: str) -> list:
        model_admin = admin.site._registry[EmailProof]
        request = RequestFactory().get("/admin/")
        request.user = type(self.user)(is_superuser=True, is_staff=True)
        with schema_context("public"):
            found, _dup = model_admin.get_search_results(
                request, EmailProof.objects.all(), term
            )
            return list(found)

    def test_exact_address_finds_the_proof(self):
        assert [proof.user_id for proof in self._search(EMAIL.upper())] == [
            str(self.user.pk)
        ]

    def test_partial_or_other_address_finds_nothing(self):
        assert self._search("jane") == []
        assert self._search("other@example.com") == []
