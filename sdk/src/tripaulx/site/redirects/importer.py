"""Load the redirects of the old site from a CSV file.

The first row names the two columns: ``from,to`` (also ``de,para`` or
``source,target``). Each line holds an old URL (absolute or a path) and its
new address. Lines are checked before anything is saved: an empty value, a
line pointing at itself, or a new address that is itself an old one (a chain)
is reported. With ``dry_run`` nothing is written.
"""

from __future__ import annotations

from collections.abc import Iterable
import csv
from dataclasses import dataclass, field

from django.db import transaction
from django.utils.translation import gettext as _

from . import normalize

HEADERS = {("from", "to"), ("de", "para"), ("source", "target")}


@dataclass
class ImportReport:
    """What an import did, or would do."""

    created: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)


def read_rows(lines: Iterable[str]) -> list[tuple[int, str, str]]:
    """Return ``(line number, from, to)`` of a CSV, checking its header."""
    reader = csv.reader(lines)
    header = tuple(cell.strip().lower() for cell in next(reader, [])[:2])
    if header not in HEADERS:
        raise ValueError(_("The first line must name the columns: from,to."))
    return [
        (
            number,
            (row[0] if row else "").strip(),
            (row[1] if len(row) > 1 else "").strip(),
        )
        for number, row in enumerate(reader, start=2)
        if row and any(cell.strip() for cell in row)
    ]


def _check(rows: list[tuple[int, str, str]], report: ImportReport) -> dict[str, str]:
    """Return ``{source: target}`` of the valid lines; report the others."""
    mapping: dict[str, str] = {}
    for number, old, new in rows:
        if not old or not new:
            report.errors.append(
                _("Line %(n)d: both columns are required.") % {"n": number}
            )
            continue
        source = normalize(old)
        if source == normalize(new):
            report.errors.append(_("Line %(n)d: it points at itself.") % {"n": number})
            continue
        mapping[source] = new
    for source, target in mapping.items():
        if normalize(target) in mapping:
            message = _(
                "%(source)s leads to %(target)s, which is also redirected: "
                "point it at the final address."
            )
            report.errors.append(message % {"source": source, "target": target})
    return mapping


def import_rows(
    rows: list[tuple[int, str, str]], *, dry_run: bool = False
) -> ImportReport:
    """Create or update the redirects of ``rows`` in the current schema."""
    from ..models import Redirect

    report = ImportReport()
    mapping = _check(rows, report)
    if report.errors:
        return report
    existing = {r.source: r for r in Redirect.objects.filter(source__in=mapping)}
    with transaction.atomic():
        for source, target in mapping.items():
            current = existing.get(source)
            if current is None:
                report.created += 1
                if not dry_run:
                    Redirect.objects.create(source=source, target=target)
            elif current.target != target:
                report.updated += 1
                if not dry_run:
                    current.target = target
                    current.save(update_fields=["target", "source", "updated_at"])
            else:
                report.unchanged += 1
    return report
