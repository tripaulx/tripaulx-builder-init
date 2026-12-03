"""``check --deploy`` refuses a production without its global index pepper."""

from django.test.utils import override_settings

from tripaulx.vault.checks import index_pepper_configured
from tripaulx.vault.pii.peppers import generate_pepper

BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}


def _ids() -> list[str]:
    return [message.id for message in index_pepper_configured()]


@override_settings(DEBUG=False, TRIPAULX={**BASE, "PII_INDEX_PEPPER": ""})
def test_production_without_a_pepper_is_an_error():
    assert _ids() == ["tripaulx.E002"]


@override_settings(DEBUG=False, TRIPAULX={**BASE, "PII_INDEX_PEPPER": "short"})
def test_a_malformed_pepper_is_an_error():
    assert _ids() == ["tripaulx.E002"]


def test_a_good_pepper_passes():
    with override_settings(
        DEBUG=False, TRIPAULX={**BASE, "PII_INDEX_PEPPER": generate_pepper()}
    ):
        assert _ids() == []


@override_settings(DEBUG=True, TRIPAULX={**BASE, "PII_INDEX_PEPPER": ""})
def test_development_derives_one_without_complaint():
    assert _ids() == []
