"""Native and web schema details a generated client depends on."""

from pathlib import Path

from django.core.management import call_command
import pytest
import yaml


def _generate(urlconf: str, folder: Path) -> dict:
    target = folder / f"{urlconf}.yml"
    options = ["--validate", "--fail-on-warn", "--file", str(target)]
    call_command("spectacular", "--urlconf", urlconf, *options)
    return yaml.safe_load(target.read_text())


@pytest.fixture(scope="module")
def schemas(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict, dict]:
    """Return the native schema and the workspace one."""
    folder = Path(tmp_path_factory.mktemp("shapes"))
    native = _generate("tripaulx.accounts.api.native.schema_urls", folder)
    return native, _generate("tests.project.urls", folder)


def _component(schema: dict, ref_holder: dict) -> dict:
    name = ref_holder["content"]["application/json"]["schema"]["$ref"]
    return schema["components"]["schemas"][name.rsplit("/", 1)[1]]


def test_the_native_logout_documents_an_optional_bearer(schemas):
    native, _web = schemas
    logout = native["paths"]["/api/native/v1/auth/logout/"]["post"]
    assert logout["security"] == [{"jwtAuth": []}, {}]


def test_errors_carry_the_field_to_fix(schemas):
    native, _web = schemas
    error = native["components"]["schemas"]["Error"]["properties"]
    assert "field" in error and "fields" in error
    register = native["paths"]["/api/native/v1/auth/register/"]["post"]
    assert "`password_rejected`" in register["responses"]["400"]["description"]
    assert "`parse_error`" in register["responses"]["400"]["description"]


def test_native_central_steps_require_the_session(schemas):
    native, _web = schemas
    components = native["components"]["schemas"]
    assert "session" in components["NativeCentralOpenedResponse"]["required"]
    start = native["paths"]["/api/native/v1/central/start/"]["post"]["responses"]
    refs = {item["$ref"] for item in _component(native, start["200"])["oneOf"]}
    assert any(ref.endswith("/NativeCentralOpenedResponse") for ref in refs)
    forget = native["paths"]["/api/native/v1/central/devices/forget/"]["post"]
    body = forget["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    assert "device_token" in components[body.rsplit("/", 1)[1]]["required"]
    role = components["CentralWorkspace"]["properties"]["role"]
    assert role["$ref"].endswith("/WorkspaceRoleEnum")


def test_second_factor_settings_document_their_real_answers(schemas):
    _native, web = schemas
    paths = web["paths"]
    codes = paths["/api/auth/mfa/recovery-codes/"]
    assert set(_component(web, codes["get"]["responses"]["200"])["properties"]) == {
        "remaining"
    }
    created = _component(web, codes["post"]["responses"]["201"])
    assert {"codes", "remaining"} <= set(created["properties"])
    confirm = paths["/api/auth/totp/confirm/"]["post"]["responses"]
    assert "recovery_codes" in _component(web, confirm["201"])["properties"]
    toggle = paths["/api/auth/passkey/password-login/"]["post"]["responses"]
    assert "email" in _component(web, toggle["200"])["properties"]
    assert "401" in toggle and "401" in confirm
