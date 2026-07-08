"""Boundary hardening: control characters, digit caps, date years.

Each parser used to accept a class of input that broke a downstream
invariant: control bytes in stored text corrupt CSV and audit
rendering, unbounded decimal digits hit Decimal context limits as
bare exceptions, and extreme years overflow board date arithmetic.
All three now refuse typed at the one validation home, while tab and
newline in notes and ordinary quantities still pass.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from stitchledger import validate as v
from stitchledger.errors import StitchError
from tests.conftest import Cli, refused_call


@pytest.mark.parametrize("text", ["a\x00b", "a\x07b", "a\x1bb", "a\x7fb"])
def test_control_characters_refuse(text: str) -> None:
    error = refused_call(v.require_text, text, "name")
    assert error.code == "control_character"


def test_tab_and_newline_in_notes_still_pass() -> None:
    assert v.require_text("line one\tindented\nline two", "note") == (
        "line one\tindented\nline two"
    )


def test_control_character_refuses_through_cli(factory: Cli) -> None:
    refused = factory.refused_create(
        "buyer", "B-CTL", name="Bad\x01Name", country="DE",
        error="control_character", expect=2,
    )
    assert refused["details"]["field"] == "name"


def test_decimal_digit_cap() -> None:
    error = refused_call(v.parse_decimal, "9" * 31, "quantity")
    assert error.code == "bad_decimal"
    error = refused_call(v.parse_decimal, Decimal("9" * 31), "quantity")
    assert error.code == "bad_decimal"
    assert v.parse_decimal("123456789.123456789", "quantity") == Decimal(
        "123456789.123456789"
    )
    # Leading zeros are not significant digits.
    assert v.parse_decimal("0.000000000000000000000000000001", "quantity") == Decimal(
        "1E-30"
    )


@pytest.mark.parametrize("text", ["1899-12-31", "2201-01-01", "9999-01-01"])
def test_extreme_years_refuse(text: str) -> None:
    error = refused_call(v.parse_date, text, "due_date")
    assert error.code == "bad_date"


def test_boundary_years_pass() -> None:
    assert v.parse_date("1900-01-01", "d").year == 1900
    assert v.parse_date("2200-12-31", "d").year == 2200
    assert v.parse_date("2026-02-28", "d").isoformat() == "2026-02-28"
