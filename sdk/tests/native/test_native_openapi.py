"""The native OpenAPI schema is valid and documents the native contract."""

from pathlib import Path

from django.core.management import call_command
import pytest
import yaml

URLCONF = "tripaulx.accounts.api.native.schema_urls"


@pytest.fixture(scope="module")
def schema(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Generate the native schema once (validated, no warning allowed)."""
    target = Path(tmp_path_factory.mktemp("native")) / "native.yml"
    call_command(
        "spectacular",
        "--urlconf",
        URLCONF,
        "--validate",
        "--fail-on-warn",
        "--file",
        str(target),
    )
    return yaml.safe_load(target.read_text())


def _operations(schema: dict):
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            yield path, method, operation


def test_every_operation_needs_the_installation_id(schema):
    for path, _method, operation in _operations(schema):
        found = {p["name"]: p for p in operation["parameters"]}
        assert found["X-Installation-Id"]["required"] is True, path
        assert operation["tags"][0] in {"native-auth", "native-central"}, path
        assert "`browser_not_allowed`" in operation["responses"]["403"]["description"]


def test_native_answers_carry_the_tokens_and_their_lifetimes(schema):
    login = schema["paths"]["/api/native/v1/auth/login/"]["post"]["responses"]
    ref = login["200"]["content"]["application/json"]["schema"]["$ref"]
    assert ref.endswith("/NativeLoginResponse")
    tokens = schema["components"]["schemas"]["NativeTokensResponse"]
    assert {"access", "refresh", "access_expires_in", "session"} <= set(
        tokens["required"]
    )
    central = schema["paths"]["/api/native/v1/central/enter/"]["post"]
    names = {p["name"]: p for p in central["parameters"]}
    assert names["X-Central-Session"]["required"] is True


def test_project_urlconfs_mount_the_native_routes():
    from django.urls import resolve

    assert resolve("/api/native/v1/auth/login/").url_name == "login"
