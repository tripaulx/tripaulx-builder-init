"""Playground route of the backlog components (404 unless ``DEBUG``).

Mount it in the workspace URLconf, at the path of ``BACKLOG_PAGE_PATH`` so the
links of the e-mails open it while developing::

    path("backlog/", include("tripaulx.backlog.urls")),

In production the ``/backlog`` route belongs to the project's own front end,
which mounts ``<tripaulx-backlog-page>``.
"""

from django.urls import path

from .views import playground

app_name = "tpsdk_backlog_playground"

urlpatterns = [
    path("", playground, name="playground"),
]
