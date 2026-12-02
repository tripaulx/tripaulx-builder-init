"""A WebAuthn challenge is handed out once, even to two concurrent callers."""

from __future__ import annotations

from typing import Any

from django.core.cache import cache

from tripaulx.accounts.services.passkeys import relying_party as rp

KEY = "tpsdk:test:challenge"


class _ReadBeforeDelete:
    """A cache where every read still sees the value, as two racing callers do.

    Both callers ran ``get`` before either one ran ``delete``; the deletes go
    to the real cache, which says which one removed the key.
    """

    def __init__(self, value: str) -> None:
        self.value = value

    def get(self, key: str) -> str:
        return self.value

    def delete(self, key: str) -> Any:
        return cache.delete(key)


def test_a_challenge_is_returned_once():
    rp.store_challenge(KEY, "abc")
    assert rp.pop_challenge(KEY) == "abc"
    assert rp.pop_challenge(KEY) is None


def test_two_callers_that_read_it_together_get_it_once(monkeypatch):
    rp.store_challenge(KEY, "abc")
    monkeypatch.setattr(rp, "cache", _ReadBeforeDelete("abc"))
    assert [rp.pop_challenge(KEY), rp.pop_challenge(KEY)] == ["abc", None]


def test_a_missing_challenge_is_none():
    cache.delete(KEY)
    assert rp.pop_challenge(KEY) is None
