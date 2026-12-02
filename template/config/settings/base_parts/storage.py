"""Static and media files."""

from .common import BASE_DIR

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Assets of the built front end (docs/frontend.md), served under /static/app/assets/.
# Only the assets folder: index.html is served by the catch-all view with its
# Content-Security-Policy; as a static file it would go out without it.
FRONTEND_ASSETS = BASE_DIR / "frontend" / "dist" / "assets"
STATICFILES_DIRS = [("app/assets", FRONTEND_ASSETS)] if FRONTEND_ASSETS.is_dir() else []
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
