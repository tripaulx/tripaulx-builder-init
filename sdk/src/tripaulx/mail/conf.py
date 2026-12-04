"""Defaults for the mail app, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

app_settings = AppSettings(
    {
        # Absolute, public URL of the logo shown at the top of HTML e-mails.
        # Empty hides the image (the product name is still shown). PNG or JPG:
        # most mail clients do not show SVG.
        "EMAIL_LOGO_URL": "",
        # Size the logo is shown at, in CSS pixels (serve it at 2x or 3x). A
        # square logo gets rounded corners; a wordmark is shown as it is.
        "EMAIL_LOGO_WIDTH": 46,
        "EMAIL_LOGO_HEIGHT": 46,
        # Brand colour of buttons and links (#rrggbb), and of the text on the
        # buttons. Check the contrast between the two (4.5:1 or more).
        "EMAIL_ACCENT_COLOR": "#0f172a",
        "EMAIL_ACCENT_TEXT_COLOR": "#ffffff",
    }
)
