"""Admin of the old site's redirects (each workspace and the platform)."""

from __future__ import annotations

from django.contrib import admin

from tripaulx.site.models import Redirect


@admin.register(Redirect)
class RedirectAdmin(admin.ModelAdmin):
    """Edit the 301 map; the hit counter shows what is still in use."""

    list_display = ("source", "target", "permanent", "hits", "last_hit_at")
    list_filter = ("permanent",)
    search_fields = ("source", "target")
    readonly_fields = ("hits", "last_hit_at", "created_at", "updated_at")
    ordering = ("source",)
