"""Partner endpoints, for the URLconf of the workspaces.

Mount under ``api/partner/``. They answer 404 in any workspace that is not an
active partner::

    path("api/partner/", include("tripaulx.partners.api.urls"))
"""

from django.urls import path

from . import views

app_name = "partners"

urlpatterns = [
    path("workspaces/", views.ClientsView.as_view(), name="clients"),
    path("workspaces/<uuid:workspace>/seats/", views.SeatsView.as_view(), name="seats"),
    path(
        "workspaces/<uuid:workspace>/seats/<int:seat>/",
        views.SeatView.as_view(),
        name="seat",
    ),
]
