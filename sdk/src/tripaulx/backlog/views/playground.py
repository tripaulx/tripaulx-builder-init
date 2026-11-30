"""DEBUG-only page that mounts the backlog web components.

A project created from the template has no front end, so this is where the
components can be seen and tried while developing. It is a development tool,
never a production page: it answers 404 unless ``DEBUG`` is on, requires a
staff session of the Django admin and hands the page a short-lived access
token of that user (the admin login is the only sign-in a bare project has).
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_GET

from tripaulx.accounts.services.tokens import refresh_for

from ..conf import app_settings


def _api_base() -> str:
    """Where the project mounted the backlog API."""
    try:
        return reverse("tpsdk_backlog:permission").removesuffix("permission/")
    except NoReverseMatch:
        return "/api/v1/backlog/"


@staff_member_required
def _page(request: HttpRequest) -> HttpResponse:
    context = {
        "api_base": _api_base(),
        "page_path": app_settings.BACKLOG_PAGE_PATH,
        "token": str(refresh_for(request.user).access_token),
    }
    return render(request, "tripaulx/backlog/playground.html", context)


@require_GET
def playground(request: HttpRequest) -> HttpResponse:
    """Render the playground for a signed-in staff user.

    Answers 404 unless ``DEBUG`` is on; anonymous visitors are sent to the
    admin login.
    """
    if not settings.DEBUG:
        raise Http404
    return _page(request)
