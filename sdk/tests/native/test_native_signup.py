"""Workspace signup from the app: the owner's session works in the new schema."""

from django.test import override_settings
import pytest
from rest_framework.test import APIClient

from tripaulx.tenants.services import bootstrap

from .helpers import COOKIES, REFRESH, app_headers

OFF = {**COOKIES, "EMAIL_VERIFICATION_REQUIRED": False}
BODY = {
    "email": "ana@example.com",
    "full_name": "Ana Maria Souza",
    "password": "a-strong-password-31",
    "password_confirm": "a-strong-password-31",
    "workspace_name": "Acme Ltda",
}


@pytest.mark.django_db
@override_settings(TRIPAULX=OFF)
def test_signup_from_the_app_opens_a_native_session_in_the_new_workspace(
    public_schema,
):
    public, _created = bootstrap.ensure_public()
    bootstrap.ensure_domain("sdk.test", public, primary=False)
    client = APIClient(HTTP_HOST="sdk.test:8000")
    client.credentials(**app_headers())
    resp = client.post("/api/native/v1/auth/signup/", BODY, format="json")
    assert resp.status_code == 201, resp.data
    session = resp.data["session"]
    assert session["refresh"] and session["session"]["id"] and not resp.cookies
    # The installation is indexed in the new schema: the app can refresh there.
    workspace = APIClient(HTTP_HOST="acme-ltda.sdk.test:8000")
    workspace.credentials(**app_headers())
    renewed = workspace.post(REFRESH, {"refresh": session["refresh"]}, format="json")
    assert renewed.status_code == 200, renewed.data
