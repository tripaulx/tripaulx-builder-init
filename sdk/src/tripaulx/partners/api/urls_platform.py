"""Platform staff endpoints of the partners, for the URLconf of the public schema.

Mount under ``api/platform/partners/``. Only active platform staff, with the
JWT of the public schema; on any other schema every route answers 404::

    path("api/platform/partners/", include("tripaulx.partners.api.urls_platform"))
"""

from django.urls import path

from .views import platform

app_name = "partners_platform"

urlpatterns = [
    path("", platform.PartnersView.as_view(), name="partners"),
    path("<uuid:workspace>/", platform.PartnerView.as_view(), name="partner"),
    path(
        "<uuid:workspace>/resend-invitation/",
        platform.ResendInvitationView.as_view(),
        name="resend-invitation",
    ),
]
