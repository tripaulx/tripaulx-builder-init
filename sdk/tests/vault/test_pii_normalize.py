"""Normalization rules and validators of personal values (no database)."""

import datetime

from django.core.exceptions import ValidationError
from django.test import override_settings
import pytest

from tripaulx.vault.pii import normalize
from tripaulx.vault.pii.validators import (
    br_cpf,
    validate_birth_date,
    validate_tax_id,
)

BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
CPF_RULES = {**BASE, "PII_TAX_ID_VALIDATORS": ("tripaulx.vault.pii.validators.br_cpf",)}


def test_email_is_trimmed_nfkc_and_case_folded():
    assert normalize.normalize_email("  Ana.Souza@Ex.COM ") == "ana.souza@ex.com"
    assert normalize.normalize_email("ａｎａ@example.com") == "ana@example.com"
    assert normalize.normalize_email("STRASSE@example.com") == "strasse@example.com"
    assert normalize.normalize_email("Straße@example.com") == "strasse@example.com"
    assert normalize.normalize_email(None) == ""


def test_email_domain():
    assert normalize.email_domain("ana@Sub.Example.com") == "sub.example.com"
    assert normalize.email_domain("Example.com") == "example.com"


def test_email_domain_is_taken_as_mail_is_delivered():
    plain = normalize.normalize_email("alice@example.com")
    for spelling in ("alice@ex\u00adample.com", "alice@exa\u200bmple.com"):
        assert normalize.normalize_email(spelling) == plain
    assert normalize.normalize_email("Ana@BÜCHER.de") == "ana@xn--bcher-kva.de"
    assert normalize.email_domain("a@b..com") == "b..com"


def test_tax_id_keeps_letters_and_digits_upper_case():
    assert normalize.normalize_tax_id(" 123.456.789-09 ") == "12345678909"
    assert normalize.normalize_tax_id("12.ABC.345/01de-35") == "12ABC34501DE35"


def test_name_collapses_spaces():
    assert normalize.normalize_name("  Ana   Maria  Souza ") == "Ana Maria Souza"


def test_unknown_purpose_uses_the_text_rule():
    assert normalize.for_purpose("badge", " AB-1 ") == "ab-1"
    assert normalize.for_purpose("tax_id", "1.2-3") == "123"


@pytest.mark.parametrize("cpf", ["529.982.247-25", "52998224725"])
def test_valid_cpf(cpf):
    br_cpf(cpf)


@pytest.mark.parametrize("cpf", ["529.982.247-24", "111.111.111-11", "1234", "ABC"])
def test_invalid_cpf(cpf):
    with pytest.raises(ValidationError):
        br_cpf(cpf)


def test_tax_id_size_always_checked_and_cpf_only_when_configured():
    validate_tax_id("")
    validate_tax_id("12345678900")
    with pytest.raises(ValidationError):
        validate_tax_id("1-2")
    with override_settings(TRIPAULX=CPF_RULES), pytest.raises(ValidationError):
        validate_tax_id("12345678900")
    with override_settings(TRIPAULX=CPF_RULES):
        validate_tax_id("529.982.247-25")


def test_birth_date_bounds():
    validate_birth_date(None)
    validate_birth_date(datetime.date(1990, 5, 17))
    for bad in (datetime.date(1899, 12, 31), datetime.date.today().replace(year=3000)):
        with pytest.raises(ValidationError):
            validate_birth_date(bad)
