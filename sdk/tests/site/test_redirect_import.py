"""Loading the old site's redirects from a CSV."""

from io import StringIO

from django.core.management import CommandError, call_command
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.models import Redirect
from tripaulx.site.redirects.importer import import_rows, read_rows


def rows(text):
    return read_rows(StringIO(text))


def test_header_names_and_blank_lines():
    assert rows("de,para\n\n/a,/b\n") == [(3, "/a", "/b")]
    assert rows("Source,Target\n/a,/b\n") == [(2, "/a", "/b")]
    with pytest.raises(ValueError):
        rows("old,new\n/a,/b\n")


class ImportTests(TenantTestCase):
    def test_problems_are_reported_and_nothing_is_saved(self):
        report = import_rows(
            rows("from,to\n/a,\n/b,/b/\n/c,/d\n/d,/e\n/ok,/fine/\n"), dry_run=False
        )
        assert len(report.errors) == 3
        assert "Line 2" in report.errors[0] and "Line 3" in report.errors[1]
        assert "/c leads to /d" in report.errors[2]
        assert not Redirect.objects.exists()

    def test_create_update_unchanged_and_dry_run(self):
        csv = "from,to\nhttps://old.example.com/Fale,/contato/\n/blog/1,/artigos/1/\n"
        preview = import_rows(rows(csv), dry_run=True)
        assert (preview.created, preview.updated) == (2, 0)
        assert not Redirect.objects.exists()

        first = import_rows(rows(csv))
        assert first.created == 2
        again = "from,to\n/fale,/fale-conosco/\n/blog/1,/artigos/1/\n"
        second = import_rows(rows(again))
        assert (second.created, second.updated, second.unchanged) == (0, 1, 1)
        assert Redirect.objects.get(source="/fale").target == "/fale-conosco/"

    def test_command(self):
        path = self.tmp_csv("from,to\n/quem-somos,/sobre/\n")
        out = StringIO()
        schema = self.tenant.schema_name
        call_command("import_redirects", path, schema=schema, stdout=out)
        assert "1 created" in out.getvalue()
        assert Redirect.objects.filter(source="/quem-somos").exists()

        bad = self.tmp_csv("from,to\n/x,/x\n")
        with pytest.raises(CommandError, match="nothing was saved"):
            call_command("import_redirects", bad, schema=schema, stderr=StringIO())

    def tmp_csv(self, text):
        import tempfile

        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        handle.write(text)
        handle.close()
        return handle.name
