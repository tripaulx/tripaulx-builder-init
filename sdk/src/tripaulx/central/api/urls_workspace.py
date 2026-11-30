"""The pass redemption, for the URLconf of the workspaces.

Mount next to the accounts API, so the default ``CENTRAL_ENTER_PATH``
(``/api/auth/enter/``) reaches it::

    path("api/auth/", include("tripaulx.central.api.urls_workspace"))
"""

from django.urls import path

from . import views

urlpatterns = [
    path("enter/", views.EnterView.as_view(), name="central-enter"),
]
