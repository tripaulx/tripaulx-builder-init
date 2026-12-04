"""Runtime configuration a client reads before rendering its auth screens."""

from __future__ import annotations

from django.db import connection
from django_tenants.utils import get_public_schema_name
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.central.conf import app_settings as central_settings
from tripaulx.core import mobile
from tripaulx.mail.services import email_available
from tripaulx.tenants.conf import app_settings as tenants_settings
from tripaulx.tenants.services import routing
from tripaulx.tenants.services.domains import (
    workspace_origin_template,
    workspace_url_template,
)

from ...conf import app_settings
from ...services import (
    attestation,
    invitations,
    profiles,
    registration,
    verification,
)
from ...services.sessions import versions
from .. import openapi
from .base import AccountsAPIView


def _profiles() -> list[dict[str, object]]:
    """Return the registration profiles with the extra fields each one takes."""
    found = []
    for key in profiles.profiles():
        required, optional = profiles.accepted_fields(key)
        found.append({"key": key, "required": required, "optional": optional})
    return found


class AuthConfigView(AccountsAPIView):
    """Feature flags of the account flows and how to reach a workspace."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]

    @openapi.CONFIG
    def get(self, request: Request) -> Response:
        """Return the configuration (nothing secret)."""
        is_public = connection.schema_name == get_public_schema_name()
        return Response(
            {
                "signup_enabled": is_public and bool(app_settings.SIGNUP_ENABLED),
                "registration_enabled": registration.enabled(),
                "registration_profiles": _profiles(),
                "registration_fields": profiles.accepted_fields()[1],
                # Informative invitations are accepted in the central login,
                # which asks the name, the password and these fields.
                "invitation_mode": invitations.mode(),
                "invitation_fields": dict(
                    zip(
                        ("required", "optional"),
                        invitations.field_names(),
                        strict=True,
                    )
                ),
                "email_verification_required": verification.required(),
                "email_available": email_available(),
                "mfa_policy": app_settings.MFA_POLICY,
                "base_domain": tenants_settings.BASE_DOMAIN,
                "workspace_origin_template": workspace_origin_template(request),
                "workspace_routing": routing.mode(),
                "workspace_url_template": workspace_url_template(request),
                # How a browser front end keeps its sessions (see the docs of
                # the web kit): tokens in HttpOnly cookies or in the body.
                "central_login_enabled": bool(central_settings.CENTRAL_LOGIN_ENABLED),
                "central_session_cookie": bool(central_settings.CENTRAL_SESSION_COOKIE),
                "refresh_cookie": bool(app_settings.REFRESH_COOKIE),
                # Native apps sign in under /api/native/v1/ (docs: mobile).
                "native_api_enabled": bool(app_settings.NATIVE_API_ENABLED),
                "native_min_versions": versions.minimums(),
                "mobile_link_paths": mobile.link_paths(),
                "attestation_mode": attestation.mode(),
                "native_device_key": str(app_settings.NATIVE_DEVICE_KEY),
            }
        )
