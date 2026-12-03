"""Defaults for the backlog app, overridable through ``settings.TRIPAULX``.

The stored screenshot follows the image door of :mod:`tripaulx.storage`
(``MAX_IMAGE_BYTES`` and ``MAX_IMAGE_PIXELS``); the options here only bound
what the browser may SEND before it is reduced.
"""

from tripaulx.core.conf import AppSettings

MIB = 1024 * 1024

app_settings = AppSettings(
    {
        # Path of the page that mounts ``<tripaulx-backlog-page>``; e-mails
        # link to ``<origin><path>?item=<id>``.
        "BACKLOG_PAGE_PATH": "/backlog",
        # Largest screenshot accepted from the browser, before it is reduced.
        "BACKLOG_SCREENSHOT_MAX_BYTES": 10 * MIB,
        # Decompression-bomb guard on the screenshot as it arrives.
        "BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS": 40_000_000,
        # Longest side of the stored screenshot, in pixels.
        "BACKLOG_SCREENSHOT_MAX_SIDE": 2560,
        # How many trusted domains and outside addresses a workspace may keep.
        "BACKLOG_MAX_TRUSTED_DOMAINS": 20,
        "BACKLOG_MAX_NOTICE_EMAILS": 50,
        # Days an outside address that was never confirmed is kept before
        # ``purge_personal_data`` deletes it.
        "BACKLOG_PENDING_NOTICE_RETENTION_DAYS": 30,
    }
)
