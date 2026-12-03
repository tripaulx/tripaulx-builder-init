"""Blind indexes: stable, per purpose, per scope; the global pepper rotates."""

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii import index as pii_index
from tripaulx.vault.pii import peppers
from tripaulx.vault.services import blind_index

BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
OLD, NEW = peppers.generate_pepper(), peppers.generate_pepper()


class WorkspaceIndexTests(TenantTestCase):
    def test_stable_hex_and_empty(self):
        value = pii_index.index("ana@example.com", "email")
        assert len(value) == 64 and int(value, 16) >= 0
        assert value == pii_index.index("ana@example.com", "email")
        assert pii_index.index("", "email") == "" and pii_index.index(None, "x") == ""
        assert pii_index.candidates("", "email") == []

    def test_normalized_before_hashing(self):
        assert pii_index.index(" ANA@Example.com", "email") == pii_index.index(
            "ana@example.com", "email"
        )

    def test_purposes_are_separate_namespaces(self):
        assert pii_index.index("12345", "email") != pii_index.index("12345", "tax_id")
        assert pii_index.index("12345", "tax_id") != blind_index("12345")

    def test_workspace_and_platform_scopes_differ(self):
        here = pii_index.index("ana@example.com", "email")
        platform = pii_index.index("ana@example.com", "email", "platform")
        connection.set_schema_to_public()
        try:
            assert pii_index.index("ana@example.com", "email") == platform
        finally:
            connection.set_tenant(self.tenant)
        assert here != platform

    def test_a_workspace_has_a_single_candidate(self):
        assert pii_index.candidates("ana@example.com", "email") == [
            pii_index.index("ana@example.com", "email")
        ]


def test_global_pepper_rotation_keeps_old_indexes_findable():
    with override_settings(TRIPAULX={**BASE, "PII_INDEX_PEPPER": OLD}):
        before = pii_index.index("ana@example.com", "email", "platform")
    rotated = {
        **BASE,
        "PII_INDEX_PEPPER": NEW,
        "PII_PREVIOUS_INDEX_PEPPERS": (OLD,),
    }
    with override_settings(TRIPAULX=rotated):
        after = pii_index.index("ana@example.com", "email", "platform")
        found = pii_index.candidates("ana@example.com", "email", "platform")
    assert after != before and found == [after, before]


def test_the_dev_pepper_derives_from_the_secret_key():
    with override_settings(SECRET_KEY="one"):
        one = peppers.current()
    with override_settings(SECRET_KEY="two"):
        assert peppers.current() != one and len(one) == 32


def test_pepper_validation():
    peppers.validate_index_pepper(NEW)
    for bad in ("", None, "not-base64!!", "c2hvcnQ="):
        with pytest.raises(ImproperlyConfigured):
            peppers.validate_index_pepper(bad)


def test_previous_peppers_are_validated_too():
    peppers.validate_index_pepper(NEW, [OLD, ""])
    for previous in (["not-base64!!"], ["c2hvcnQ="], [NEW]):
        with pytest.raises(ImproperlyConfigured):
            peppers.validate_index_pepper(NEW, previous)


def test_generate_command_prints_a_valid_pepper(capsys):
    call_command("generate_pii_pepper")
    line = capsys.readouterr().out.splitlines()[0]
    name, value = line.split("=", 1)
    assert name == "APP_PII_INDEX_PEPPER"
    peppers.validate_index_pepper(value)
