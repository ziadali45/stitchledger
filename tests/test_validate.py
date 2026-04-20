"""Parser outcomes: exact values accepted, bad input refused loudly."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import refused_call

from stitchledger import validate as v


@pytest.mark.parametrize(
    ("raw", "cents"),
    [("0", 0), ("0.01", 1), ("12.34", 1234), ("1000", 100000), ("-2.50", -250), (" 7.5 ", 750)],
)
def test_money_parses_exactly(raw: str, cents: int) -> None:
    assert v.parse_money_cents(raw, "amount") == cents


@pytest.mark.parametrize("raw", ["12.345", "abc", "", "1,000.00", "NaN", "inf"])
def test_money_refuses_fractional_and_garbage(raw: str) -> None:
    error = refused_call(v.parse_money_cents, raw, "amount")
    assert error.exit_code == 2


@pytest.mark.parametrize(
    ("cents", "text"), [(0, "0.00"), (1, "0.01"), (1234, "12.34"), (-250, "-2.50")]
)
def test_format_money(cents: int, text: str) -> None:
    assert v.format_money(cents) == text


@pytest.mark.parametrize("raw", ["PO-1", "B_01", "a/b.c", "X"])
def test_codes_accepted(raw: str) -> None:
    assert v.require_code(raw) == raw


@pytest.mark.parametrize("raw", ["", " has space", "-lead", "a b", "x" * 65, "semi;colon"])
def test_codes_refused(raw: str) -> None:
    error = refused_call(v.require_code, raw)
    assert error.code in {"bad_code", "blank_field", "field_too_long"}


def test_text_blank_and_long() -> None:
    refused_call(v.require_text, "   ", "name")
    refused_call(v.require_text, "x" * 201, "name")
    assert v.optional_text(None, "name") == ""
    assert v.optional_text(" hi ", "name") == "hi"


def test_email() -> None:
    assert v.require_email("a@example.com") == "a@example.com"
    for bad in ("plain", "a@b", "a b@c.com", "@x.com"):
        refused_call(v.require_email, bad)


@pytest.mark.parametrize(("raw", "value"), [("42", 42), (7, 7), ("-3", -3), ("+9", 9)])
def test_parse_int(raw: object, value: int) -> None:
    assert v.parse_int(raw, "n") == value


@pytest.mark.parametrize("raw", ["4.5", "x", True, None, 1.5])
def test_parse_int_refuses(raw: object) -> None:
    refused_call(v.parse_int, raw, "n")


def test_ranges() -> None:
    assert v.positive_int("5", "n") == 5
    assert v.nonnegative_int("0", "n") == 0
    assert v.bp_range("10000", "bp") == 10000
    for fn, raw in ((v.positive_int, "0"), (v.nonnegative_int, "-1"), (v.bp_range, "10001")):
        error = refused_call(fn, raw, "n")
        assert error.code == "out_of_range"


def test_decimal_range() -> None:
    assert v.decimal_range("1.25", "m", "0", "10") == Decimal("1.25")
    assert v.decimal_range("0", "m", "0", "10", allow_zero=True) == 0
    for raw in ("0", "-1", "11", "abc"):
        refused_call(v.decimal_range, raw, "m", "0", "10")
    # Plain notation only: no underscores, exponents or infinities.
    assert v.parse_decimal("-0.5", "m") == Decimal("-0.5")
    for raw in ("1_000", "1e3", "1E-2", "Infinity", "NaN", "1,000", ""):
        error = refused_call(v.parse_decimal, raw, "m")
        assert error.code == "bad_decimal"


def test_dates_and_choices() -> None:
    assert v.parse_date("2026-02-28", "d").isoformat() == "2026-02-28"
    refused_call(v.parse_date, "28/02/2026", "d")
    assert v.require_choice("sea", "method", ("sea", "air")) == "sea"
    error = refused_call(v.require_choice, "rail", "method", ("sea", "air"))
    assert error.code == "bad_choice"


def test_escape_like() -> None:
    assert v.escape_like("50%_x\\") == "50\\%\\_x\\\\"
    # Half-up: an exact half rounds away from zero, never to even.
    assert v.quantize(Decimal("1.005")) == Decimal("1.01")
    assert v.quantize(Decimal("1.015")) == Decimal("1.02")
    assert v.money_range("0", "amount", allow_zero=True) == 0
    refused_call(v.money_range, "0", "amount")
