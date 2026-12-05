"""Static and media files."""

from .common import BASE_DIR

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# The Vite build of static_src/ (docs/frontend.md), served under /static/app/assets/.
# Only the assets folder: the manifest (static_build/.vite/) and an index.html
# never get published, and static_src/ (the TypeScript) is never collected.
FRONTEND_ASSETS = BASE_DIR / "static_build" / "assets"
STATICFILES_DIRS = [("app/assets", FRONTEND_ASSETS)] if FRONTEND_ASSETS.is_dir() else []
# Content-hashed files (Vite's main-AbCd1234.js) are cached for a year.
WHITENOISE_IMMUTABLE_FILE_TEST = "tripaulx.site.static.immutable_file_test"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
