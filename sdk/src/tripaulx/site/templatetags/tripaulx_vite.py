"""Template tags of the Vite build.

``{% vite_entry %}`` is all a page needs: the stylesheets, the preloads and the
module script, each with the CSP nonce::

    {% load tripaulx_vite %}
    {% vite_entry "src/islands/listing.tsx" %}
    <div id="listing-root" data-id="{{ listing.pk }}"></div>
    {{ bootstrap|json_script:"listing-data" }}

The lower-level tags return URLs for pages that lay out the tags themselves.
A missing entry renders nothing, so a page still works before the first build.
"""

from __future__ import annotations

from typing import Any

from django import template
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString, mark_safe

from .. import vite
from ..nonce import for_context as _nonce

register = template.Library()


@register.simple_tag
def vite_asset(entry: str) -> str:
    """Return the URL of an entry's module script."""
    return vite.asset_url(entry)


@register.simple_tag
def vite_css(entry: str) -> list[str]:
    """Return the stylesheet URLs of an entry (shared chunks included)."""
    return vite.css_urls(entry)


@register.simple_tag
def vite_preload(entry: str) -> list[str]:
    """Return the URLs of the chunks an entry imports."""
    return vite.preload_urls(entry)


@register.simple_tag(takes_context=True)
def vite_hmr(context: template.Context) -> SafeString:
    """Return the dev server client script (only with DEBUG and a dev server).

    Put it once in the base template, before any entry. React's refresh
    runtime needs the preamble that ``@vitejs/plugin-react`` normally injects
    into ``index.html``; Django pages get it here.
    """
    server = vite.dev_server()
    if not server:
        return mark_safe("")
    nonce = _nonce(context)
    preamble = (
        f'import RefreshRuntime from "{server}/@react-refresh";'
        "RefreshRuntime.injectIntoGlobalHook(window);"
        "window.$RefreshReg$ = () => {};window.$RefreshSig$ = () => (type) => type;"
        "window.__vite_plugin_react_preamble_installed__ = true;"
    )
    return format_html(
        '<script type="module" nonce="{}">{}</script>'
        '<script type="module" nonce="{}" src="{}/@vite/client"></script>',
        nonce,
        mark_safe(preamble),
        nonce,
        server,
    )


@register.simple_tag(takes_context=True)
def vite_entry(context: template.Context, entry: str, **attrs: Any) -> SafeString:
    """Return the link and script tags of an entry, with the CSP nonce.

    A stylesheet entry (``src/styles/site.css``) renders a single ``<link>``.
    """
    script = vite.asset_url(entry)
    if not script:
        return mark_safe("")
    nonce = _nonce(context)
    if entry.endswith(vite.STYLE_SUFFIXES):
        link = '<link rel="stylesheet" href="{}" nonce="{}">'
        return format_html(link, script, nonce)
    styles = format_html_join(
        "",
        '<link rel="stylesheet" href="{}" nonce="{}">',
        ((href, nonce) for href in vite.css_urls(entry)),
    )
    preloads = format_html_join(
        "",
        '<link rel="modulepreload" href="{}" nonce="{}">',
        ((href, nonce) for href in vite.preload_urls(entry)),
    )
    extra = format_html_join("", ' {}="{}"', attrs.items())
    module = format_html(
        '<script type="module" src="{}" nonce="{}"{}></script>', script, nonce, extra
    )
    return mark_safe(f"{styles}{preloads}{module}")
