"""Django template engine (the admin, e-mails and the public site)."""

from .common import BASE_DIR

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                # {{ csp_nonce }} for inline scripts and JSON-LD.
                "django.template.context_processors.csp",
                # site.crawler / site.agent / site.lazy_load (tripaulx.site).
                "tripaulx.site.agents.bots.site",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
