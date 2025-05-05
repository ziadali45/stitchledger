"""Operator spread board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_operator_spread_seeded_line(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-1", name="Amina", efficiency_bp=8000)
    board = factory.ok("people efficiency-spread", as_of="2026-03-20")
    assert board["lines"] >= 1
    (row,) = board["rows"]
    assert row["line"] == "L-1"
    assert row["operators"] >= 1


def test_operator_spread_dispersed(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-SLOW", name="Slow", efficiency_bp=4000)
    factory.line_operator(operator_code="OP-FAST", name="Fast", efficiency_bp=9500)
    board = factory.negative("people efficiency-spread", as_of="2026-03-20")
    assert board["verdict"] == "spread_dispersed"
    (row,) = board["rows"]
    assert row["range_bp"] >= 5500
    assert row["below_sixty"] >= 1
