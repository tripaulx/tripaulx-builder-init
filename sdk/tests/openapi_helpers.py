"""Check that real answers match the documented response serializers."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import PolymorphicProxySerializer


def _shape(serializer: Any) -> tuple[set[str], set[str]]:
    """Return the declared and the required fields of a serializer."""
    fields = serializer().fields if isinstance(serializer, type) else serializer.fields
    required = {name for name, field in fields.items() if field.required}
    return set(fields), required


def problems(serializer: Any, data: dict[str, Any]) -> list[str]:
    """Return what ``data`` does wrong against ``serializer`` (empty: fine)."""
    declared, required = _shape(serializer)
    found = [f"undeclared field {name!r}" for name in set(data) - declared]
    found += [f"missing field {name!r}" for name in required - set(data)]
    return found


def assert_documented(serializer: Any, data: dict[str, Any]) -> None:
    """Fail unless ``data`` fits ``serializer`` (or one of a ``oneOf``)."""
    if isinstance(serializer, PolymorphicProxySerializer):
        options = list(serializer.serializers)
        reports = [problems(option, data) for option in options]
        assert any(not report for report in reports), reports
        return
    report = problems(serializer, data)
    assert not report, report
