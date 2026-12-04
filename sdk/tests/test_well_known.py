"""The associated-domain files: on any host, JSON, never the front end."""

from pathlib import Path
import tempfile

from django.test import Client, override_settings
import pytest

from tests.test_mobile_apps import BOTH, TEAM_APP

AASA = "/.well-known/apple-app-site-association"
ASSETLINKS = "/.well-known/assetlinks.json"


@pytest.mark.parametrize("host", ["sdk.test", "acme.sdk.test", "10.0.0.7:8000"])
@override_settings(TRIPAULX=BOTH)
def test_served_as_json_on_any_host_without_a_lookup(host):
    client = Client(HTTP_HOST=host)
    apple = client.get(AASA)
    android = client.get(ASSETLINKS)
    assert apple.status_code == android.status_code == 200
    assert apple["Content-Type"] == "application/json"
    assert apple.json()["webcredentials"] == {"apps": [TEAM_APP]}
    assert android.json()[0]["target"]["package_name"] == "com.example.app"
    assert "max-age" in apple["Cache-Control"]


@pytest.mark.parametrize("path", [AASA, ASSETLINKS])
def test_without_apps_a_json_404(path):
    response = Client(HTTP_HOST="sdk.test").get(path)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.django_db
def test_the_front_end_never_answers_a_well_known_path():
    index = Path(tempfile.mkdtemp()) / "index.html"
    index.write_text("<title>front-end</title>", encoding="utf-8")
    with override_settings(TRIPAULX={"SPA_INDEX": str(index)}):
        response = Client(HTTP_HOST="sdk.test").get("/.well-known/security.txt")
    assert response.status_code == 404
    assert b"front-end" not in response.content
