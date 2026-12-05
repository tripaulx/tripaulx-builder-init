"""Production settings (CapRover). Fails fast on unsafe configuration."""

from tripaulx.core.crypto import validate_field_key
from tripaulx.settings.security import allowed_hosts, https_origins
from tripaulx.vault.master import validate_master_key
from tripaulx.vault.pii.peppers import validate_index_pepper

from .base import *  # noqa: F401, F403
from .base_parts.common import get_env, get_env_bool, get_env_list
from .base_parts.tripaulx import TRIPAULX

SECRET_KEY = get_env("SECRET_KEY", required=True)

DEBUG = get_env_bool("DEBUG", default=False)
if DEBUG:
    raise RuntimeError("DEBUG=True is not allowed in production.")

ALLOWED_HOSTS = allowed_hosts(
    TRIPAULX["BASE_DOMAIN"],
    *TRIPAULX["BOOTSTRAP_DOMAINS"],
    *get_env_list("ALLOWED_HOSTS"),
)
CSRF_TRUSTED_ORIGINS = get_env_list(
    "CSRF_TRUSTED_ORIGINS", default=https_origins(ALLOWED_HOSTS)
)

# CapRover terminates TLS in nginx; trust its forwarded headers.
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = get_env_bool("SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

REDIS_URL = get_env("REDIS_URL", "")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }

# Encrypted fields (Mailgun key, TOTP secrets) need a real key in production.
validate_field_key(TRIPAULX["FIELD_ENCRYPTION_KEY"])
# Workspace keys of the vault are wrapped by this one: never derived in prod.
validate_master_key(TRIPAULX["VAULT_MASTER_KEY"])
# Blind indexes of personal data in the public schema: never derived in prod.
validate_index_pepper(
    TRIPAULX["PII_INDEX_PEPPER"], TRIPAULX["PII_PREVIOUS_INDEX_PEPPERS"]
)

# Never the console backend in production. Mailgun is configured in the public
# admin; until it is ready, e-mail goes through SMTP (MAIL_* variables).
_SMTP = "django.core.mail.backends.smtp.EmailBackend"
_MAILGUN = "tripaulx.mail.backends.MailgunEmailBackend"
_SMTP_OPTIONS = {
    "host": get_env("MAIL_HOST", "localhost"),
    "port": int(get_env("MAIL_PORT", "587")),
    "username": get_env("MAIL_USER", ""),
    "password": get_env("MAIL_PASSWORD", ""),
    "use_tls": get_env_bool("MAIL_USE_TLS", default=True),
}
_SMTP_READY = bool(get_env("MAIL_HOST", ""))
_MAIL_BACKEND = get_env("MAIL_BACKEND", _MAILGUN)
# Console, or SMTP without MAIL_HOST (no provider yet), become Mailgun: it
# sends once configured in the admin and, until then, falls back to SMTP when
# MAIL_HOST is set or drops the message, so nothing fails for lack of e-mail.
# ``GET /api/auth/config/`` reports ``email_available`` accordingly.
if _MAIL_BACKEND == "django.core.mail.backends.console.EmailBackend" or (
    _MAIL_BACKEND == _SMTP and not _SMTP_READY
):
    _MAIL_BACKEND = _MAILGUN
_FALLBACK = (
    {"fallback_backend": _SMTP, "fallback_options": _SMTP_OPTIONS}
    if _SMTP_READY
    else {"fallback_backend": "django.core.mail.backends.dummy.EmailBackend"}
)
MAILERS = {
    "default": {
        "BACKEND": _MAIL_BACKEND,
        "OPTIONS": (_FALLBACK if _MAIL_BACKEND == _MAILGUN else _SMTP_OPTIONS),
    },
}

WHITENOISE_MAX_AGE = 31536000
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
