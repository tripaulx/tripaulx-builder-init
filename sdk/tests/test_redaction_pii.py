"""Redaction of personal data: documents, IPs, tokens and exceptions."""

import logging
import sys

import pytest

from tripaulx.core.logs.redaction import MASK, RedactSecretsFilter, redact


@pytest.mark.parametrize(
    ("raw", "leaked"),
    [
        ("cpf 529.982.247-25 refused", "529.982.247-25"),
        ("cpf 52998224725 refused", "52998224725"),
        ("cnpj 12.345.678/0001-95", "12.345.678/0001-95"),
        ("from 203.0.113.7 at night", "203.0.113.7"),
        ("from 2001:db8::1 at night", "2001:db8::1"),
        ("GET /accept?token=Zk3_d9-AbCdEfGh123&x=1", "Zk3_d9-AbCdEfGh123"),
        ("entry_pass=abcdefghijkl", "abcdefghijkl"),
        ("to o'brien@example.com", "brien"),
        ("to first&last@example.com", "first&last"),
        ("to {x}~y@example.com", "~y"),
    ],
)
def test_personal_data_is_masked(raw, leaked):
    redacted = redact(raw)
    assert leaked not in redacted and MASK in redacted


@pytest.mark.parametrize(
    "plain",
    ["at 12:30:45", "Django 6.1.3", "took 1733184000000 ms", "version 999.1.2.3"],
)
def test_times_versions_and_timestamps_survive(plain):
    assert redact(plain) == plain


def test_the_exception_of_a_record_is_masked():
    try:
        raise ValueError("recipient jane@example.com refused, cpf 529.982.247-25")
    except ValueError:
        record = logging.LogRecord(
            "x", logging.ERROR, __file__, 1, "send failed", (), None
        )
        record.exc_info = sys.exc_info()
    RedactSecretsFilter().filter(record)
    output = logging.Formatter().format(record)
    assert "jane@example.com" not in output and "529.982" not in output
    assert "ValueError" in output
