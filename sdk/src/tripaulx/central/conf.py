"""Defaults for the central login, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

HOUR = 60 * 60

app_settings = AppSettings(
    {
        # Off answers every central endpoint (and the pass redemption) with 404.
        "CENTRAL_LOGIN_ENABLED": True,
        # --- E-mail code that proves the mailbox ---
        "CENTRAL_CODE_LENGTH": 6,
        "CENTRAL_CODE_TTL_SECONDS": 600,
        "CENTRAL_CODE_MAX_ATTEMPTS": 5,
        # Asking again sooner reuses the code already sent (no new e-mail).
        "CENTRAL_CODE_RESEND_COOLDOWN": 60,
        "CENTRAL_CODES_PER_EMAIL_PER_HOUR": 5,
        "CENTRAL_CODE_FAILURES_PER_EMAIL_PER_HOUR": 20,
        "CENTRAL_STARTS_PER_IP_PER_HOUR": 30,
        # Codes sent per hour to addresses with no workspace at all. The
        # answer is the same either way; this only caps bounces. 0 sends a
        # code only to addresses that have a workspace.
        "CENTRAL_UNKNOWN_SENDS_PER_HOUR": 60,
        # --- Trusted browser: skips the e-mail code, never the password ---
        "CENTRAL_TRUSTED_DEVICES": True,
        "CENTRAL_DEVICE_MAX_AGE": 30 * 24 * HOUR,
        # --- Central session: the proven e-mail and its unlocked workspaces ---
        "CENTRAL_SESSION_SECONDS": 12 * HOUR,
        # Keep the session token in an HttpOnly cookie instead of the JSON
        # body (browser front ends served from the public hostname).
        "CENTRAL_SESSION_COOKIE": False,
        "CENTRAL_SESSION_COOKIE_NAME": "tpsdk_central",
        # The trusted-browser token follows CENTRAL_SESSION_COOKIE: with it on,
        # the token lives in this HttpOnly cookie and never in a body.
        "CENTRAL_DEVICE_COOKIE_NAME": "tpsdk_central_device",
        # --- Password asked to unlock a workspace ---
        "CENTRAL_PASSWORD_MAX_FAILURES": 5,
        "CENTRAL_PASSWORD_WINDOW_SECONDS": 15 * 60,
        # --- Entry pass ---
        "CENTRAL_PASS_TTL_SECONDS": 60,
        # Where the project mounts ``central.api.urls_workspace``, inside a
        # workspace. The central side appends it to the workspace address.
        "CENTRAL_ENTER_PATH": "/api/auth/enter/",
        # The same, for passes asked for by a native app (``/api/native/v1/``).
        "CENTRAL_NATIVE_ENTER_PATH": "/api/native/v1/auth/enter/",
        # Origins allowed to redeem a pass besides the public hostnames (e.g.
        # a front end served from another origin).
        "CENTRAL_ORIGINS": (),
        # HttpOnly cookie that binds a pass to the browser that asked for it,
        # in cookie mode (see ``services.pass_binding``).
        "CENTRAL_PASS_BIND_COOKIE_NAME": "tpsdk_pass_bind",
        # --- Platform staff entering a workspace for support ---
        # E-mail of the support account inside each workspace. Empty turns
        # the feature off. See ``services.support``.
        "CENTRAL_SUPPORT_EMAIL": "",
        # Create that account in every new workspace.
        "CENTRAL_SUPPORT_AUTOCREATE": False,
        # Workspaces read for one e-mail (people with seats in many of them).
        "CENTRAL_MAX_WORKSPACES": 200,
        # --- Retention (``purge_personal_data``) ---
        # Days an expired central session or trusted browser (with its
        # encrypted IP and user agent) is kept for abuse investigation before
        # it is deleted. 0 deletes it as soon as it expires.
        "CENTRAL_RETENTION_DAYS": 0,
    }
)
