"""The brand of the HTML e-mails: accent colour and logo size."""

from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings
import pytest

from tripaulx.mail.checks import brand_settings
from tripaulx.mail.services import brand_context, render_mail

WORDMARK = {
    "APP_NAME": "Acme",
    "EMAIL_LOGO_URL": "https://example.com/wordmark.png",
    "EMAIL_LOGO_WIDTH": 125,
    "EMAIL_LOGO_HEIGHT": 28,
    "EMAIL_ACCENT_COLOR": "#207656",
    "EMAIL_ACCENT_TEXT_COLOR": "#FFFFFF",
}
NOTICE = {
    "url": "https://acme.test/entrar",
    "days": 7,
    "inviter": "ana@acme.test",
    "workspace": "Acme",
    "role": "Member",
}


@override_settings(TRIPAULX=WORDMARK)
def test_a_wordmark_keeps_its_size_and_square_corners():
    _text, html = render_mail("invite_notice", NOTICE)
    assert 'width="125" height="28"' in html
    assert "border-radius:11px" not in html.split("<img", 1)[1].split(">", 1)[0]


@override_settings(TRIPAULX=WORDMARK)
def test_buttons_and_links_use_the_accent():
    _text, html = render_mail("invite_notice", NOTICE)
    assert "background:#207656;color:#FFFFFF;" in html
    assert 'href="https://acme.test/entrar" style="color:#207656;"' in html
    _text, html = render_mail("invite", {"url": "https://acme.test/x", "days": 7})
    assert "background:#207656;" in html
    assert brand_settings() == []


@override_settings(TRIPAULX={"EMAIL_LOGO_WIDTH": 46, "EMAIL_LOGO_HEIGHT": 46})
def test_a_square_logo_is_rounded():
    assert brand_context()["logo_rounded"] is True


BAD = {
    "EMAIL_ACCENT_COLOR": "red;background:url(x)",
    "EMAIL_ACCENT_TEXT_COLOR": "#fff",
    "EMAIL_LOGO_WIDTH": "125px",
    "EMAIL_LOGO_HEIGHT": 0,
}


@override_settings(TRIPAULX=BAD)
def test_bad_values_never_reach_the_markup():
    context = brand_context()
    assert context["accent"] == "#0f172a" and context["accent_text"] == "#ffffff"
    assert context["logo_width"] == 46 and context["logo_height"] == 46
    _text, html = render_mail("invite_notice", NOTICE)
    assert "url(x)" not in html


@override_settings(TRIPAULX=BAD)
def test_bad_values_fail_the_system_check():
    problems = brand_settings()
    assert len(problems) == 4
    assert {p.id for p in problems} == {"tripaulx.E004"}
    with pytest.raises(SystemCheckError):
        call_command("check")
