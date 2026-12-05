"""Template tags of the site's SEO.

{% load tripaulx_seo %}
{% seo_head meta %}                      {# a SeoMeta from the view #}
{% seo_head title=_("Home") description=summary image="img/og.jpg" %}
{% organization_jsonld kind="RealEstateAgent" %}
{% jsonld payload %}                     {# any dict #}
{% public_facts as facts %}{{ facts.phone.display }}
"""

from __future__ import annotations

from typing import Any

from django import template
from django.utils.safestring import SafeString, mark_safe

from ..conf import site_name
from ..nonce import for_context
from ..seo import jsonld as ld
from ..seo import meta
from ..seo.facts import PublicFacts
from ..seo.registry import registry

register = template.Library()


def facts_of_site() -> PublicFacts | None:
    """Return the registered public facts of the current schema."""
    value = registry.get("facts")
    return value() if callable(value) else value


@register.simple_tag(takes_context=True)
def seo_head(
    context: template.Context, page: meta.SeoMeta | None = None, **fields: Any
) -> SafeString:
    """Return the title, canonical, description and Open Graph tags."""
    request = context.get("request")
    if request is None:
        return mark_safe("")
    page = page or meta.SeoMeta(**{"title": site_name(), **fields})
    return meta.render(request, page)


@register.simple_tag(takes_context=True)
def jsonld(context: template.Context, payload: Any) -> SafeString:
    """Return a JSON-LD script of ``payload`` with the CSP nonce."""
    if not payload:
        return mark_safe("")
    return ld.script(payload, for_context(context))


@register.simple_tag(takes_context=True)
def organization_jsonld(
    context: template.Context, kind: str = "Organization"
) -> SafeString:
    """Return the organization JSON-LD of the registered public facts."""
    facts = facts_of_site()
    if facts is None:
        return mark_safe("")
    return ld.script(ld.organization(facts, kind=kind), for_context(context))


@register.simple_tag
def public_facts() -> PublicFacts | None:
    """Return the registered public facts (``{% public_facts as facts %}``)."""
    return facts_of_site()
