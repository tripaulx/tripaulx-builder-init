"""The OpenAPI schema of both URLconfs is valid and documents the auth flows."""

from pathlib import Path

from django.core.management import call_command
import pytest
import yaml

URLCONFS = ("tests.project.urls", "tests.project.urls_public")


def _schema(urlconf: str, tmp_path: Path) -> dict:
    target = tmp_path / f"{urlconf}.yml"
    call_command(
        "spectacular",
        "--urlconf",
        urlconf,
        "--validate",
        "--fail-on-warn",
        "--file",
        str(target),
    )
    return yaml.safe_load(target.read_text())


@pytest.fixture(scope="module")
def schemas(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict]:
    """Generate (validated, no warning allowed) both schemas once."""
    folder = tmp_path_factory.mktemp("openapi")
    return {urlconf: _schema(urlconf, folder) for urlconf in URLCONFS}


def _post(schema: dict, path: str) -> dict:
    return schema["paths"][path]["post"]


def test_login_answers_a_challenge_or_a_session(schemas):
    for schema in schemas.values():
        ok = _post(schema, "/api/auth/login/")["responses"]["200"]
        ref = ok["content"]["application/json"]["schema"]["$ref"]
        assert ref.endswith("/LoginResponse")
        one_of = schema["components"]["schemas"]["LoginResponse"]["oneOf"]
        assert {item["$ref"].rsplit("/", 1)[1] for item in one_of} == {
            "MfaChallengeResponse",
            "SessionResponse",
        }


def test_status_codes_and_errors_are_documented(schemas):
    workspace, public = schemas.values()
    login = _post(workspace, "/api/auth/login/")["responses"]
    assert {"400", "401", "403", "429"} <= set(login)
    error = login["401"]["content"]["application/json"]["schema"]["$ref"]
    assert error.endswith("/Error")
    assert "`invalid_credentials`" in login["401"]["description"]
    assert set(_post(workspace, "/api/auth/logout/")["responses"]) >= {"204"}
    assert "201" in _post(workspace, "/api/auth/register/")["responses"]
    assert "201" in _post(public, "/api/auth/signup/")["responses"]
    assert "204" in _post(public, "/api/central/forget/")["responses"]
    assert "204" in _post(public, "/api/central/devices/forget/")["responses"]
    error = public["components"]["schemas"]["Error"]
    assert set(error["required"]) == {"detail", "code"}


def test_anonymous_auth_routes_take_no_bearer(schemas):
    workspace = schemas["tests.project.urls"]
    for path in ("/api/auth/login/", "/api/auth/login/verify/", "/api/auth/enter/"):
        assert _post(workspace, path)["security"] == [{}], path


def test_central_steps_document_their_session_header(schemas):
    public = schemas["tests.project.urls_public"]
    params = _post(public, "/api/central/enter/")["parameters"]
    assert any(p["name"] == "X-Central-Session" for p in params)
    names = set(public["components"]["schemas"])
    assert {"CentralCodeRequest", "CodeRequest"} <= names


def test_invitation_routes_document_their_codes(schemas):
    public = schemas["tests.project.urls_public"]
    accept = _post(public, "/api/central/invitations/accept/")["responses"]
    assert "`invitation_invalid`" in accept["400"]["description"]
    assert "`locked`" in accept["429"]["description"] and "404" in accept
    entry = public["components"]["schemas"]["CentralWorkspace"]["properties"]
    assert "invitation" in entry
    workspace = schemas["tests.project.urls"]
    link = _post(workspace, "/api/auth/invitations/accept/")["responses"]
    assert "`invitation_link_disabled`" in link["403"]["description"]
