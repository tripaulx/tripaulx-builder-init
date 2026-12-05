"""JSON-LD: structured data in a ``<script>`` that can never be broken out of.

``<``, ``>`` and ``&`` are written as JSON escapes, so text such as
``</script>`` inside a value stays text. The tag carries the CSP nonce.
"""

from __future__ import annotations

from collections.abc import Iterable
import json
from typing import Any

from django.utils.html import format_html
from django.utils.safestring import SafeString, mark_safe

from .facts import OpeningHours, PublicFacts

_ESCAPES = {ord("<"): "\\u003c", ord(">"): "\\u003e", ord("&"): "\\u0026"}


def dumps(payload: Any) -> str:
    """Return compact JSON safe to place inside a ``<script>`` element."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return raw.translate(_ESCAPES)


def script(payload: Any, nonce: str = "") -> SafeString:
    """Return the ``<script type="application/ld+json">`` of ``payload``."""
    return format_html(
        '<script type="application/ld+json" nonce="{}">{}</script>',
        nonce,
        mark_safe(dumps(payload)),
    )


def organization(
    facts: PublicFacts,
    *,
    kind: str = "Organization",
    knows_about: Iterable[str] = (),
) -> dict[str, Any]:
    """Return the ``Organization`` (or ``kind``) block of the public facts.

    ``kind`` may be any schema.org subtype: ``LocalBusiness``,
    ``RealEstateAgent``, ``MedicalClinic``...
    """
    block: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": kind,
        "@id": f"{facts.url.rstrip('/')}/#organization",
        "name": facts.name,
        "url": facts.url,
    }
    optional = {
        "legalName": facts.legal_name,
        "taxID": facts.tax_id,
        "logo": facts.logo,
        "description": facts.description,
        "email": facts.email,
        "telephone": facts.phone.schema if facts.phone else "",
        "foundingDate": str(facts.founding_year or ""),
        "areaServed": facts.area_served,
    }
    block.update({key: value for key, value in optional.items() if value})
    if facts.address:
        block["address"] = facts.address.as_schema()
    if facts.same_as:
        block["sameAs"] = list(facts.same_as)
    if facts.hours:
        block["openingHoursSpecification"] = opening_hours(facts.hours)
    if topics := list(knows_about):
        block["knowsAbout"] = topics
    return block


def opening_hours(hours: Iterable[OpeningHours]) -> list[dict[str, Any]]:
    """Return the ``openingHoursSpecification`` list."""
    return [
        {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": list(item.days),
            "opens": item.opens,
            "closes": item.closes,
        }
        for item in hours
    ]


def breadcrumbs(items: Iterable[tuple[str, str]]) -> dict[str, Any]:
    """Return a ``BreadcrumbList`` of ``(name, absolute URL)`` pairs."""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": index, "name": name, "item": url}
            for index, (name, url) in enumerate(items, start=1)
        ],
    }
