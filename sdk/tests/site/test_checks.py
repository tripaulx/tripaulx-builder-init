"""The sources and the manifest of the front end never get published."""

from tripaulx.site import checks
from tripaulx.site.static import immutable_file_test


def ids(messages):
    return [message.id for message in messages]


def test_manifest_outside_static_folders_is_fine(manifest, settings, tmp_path):
    assets = manifest.parent.parent / "assets"
    assets.mkdir()
    settings.STATICFILES_DIRS = [("app/assets", assets)]
    settings.STATIC_ROOT = tmp_path / "staticfiles"
    assert checks.vite_manifest() == []


def test_manifest_inside_a_static_folder_warns(manifest, settings):
    settings.STATICFILES_DIRS = [("app", manifest.parent.parent)]
    assert ids(checks.vite_manifest()) == ["tripaulx.W005"]


def test_source_maps_in_a_static_folder(settings, tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "main-AbCd1234.js").write_text("x")
    (assets / "types.d.ts").write_text("x")  # declarations reveal nothing
    settings.STATICFILES_DIRS = [assets]
    assert checks.sources_not_served() == []

    (assets / "main-AbCd1234.js.map").write_text("{}")
    settings.DEBUG = False
    assert ids(checks.sources_not_served()) == ["tripaulx.E007"]
    settings.DEBUG = True
    assert ids(checks.sources_not_served()) == ["tripaulx.W006"]


def test_typescript_sources_in_a_static_folder(settings, tmp_path):
    (tmp_path / "App.tsx").write_text("x")
    settings.STATICFILES_DIRS = [tmp_path]
    settings.DEBUG = False
    assert ids(checks.sources_not_served()) == ["tripaulx.E007"]


def test_preview_needs_a_code(settings):
    on = {"PREVIEW_MODE": True, "PREVIEW_CODE": "12"}
    settings.TRIPAULX = {**settings.TRIPAULX, **on}
    assert ids(checks.preview_settings()) == ["tripaulx.E008"]
    settings.TRIPAULX = {**settings.TRIPAULX, "PREVIEW_CODE": "482913"}
    assert checks.preview_settings() == []


def test_vite_and_django_hashes_are_immutable():
    assert immutable_file_test("", "/static/app/assets/listing-AbCd1234.js")
    assert immutable_file_test("", "/static/app/assets/index-a_B-c1d2.css")
    assert immutable_file_test("", "/static/admin/css/base.3f2a9c1b7d4e.css")
    assert not immutable_file_test("", "/static/img/logo.png")
    assert not immutable_file_test("", "/static/app/assets/main.js")
