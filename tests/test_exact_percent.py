"""Exact percent and basis-point reporting, half-up everywhere.

Report SQL used float ``ROUND(x * 100.0 / y, 2)`` and truncating
integer bp division, while Python quantize used half-even: three
answers at an exact half. Fragments in report_types and
validate.quantize now state one mode, half-up, in Decimal.
"""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, make_invoice, produce

from stitchledger import validate as v
from stitchledger.report_types import bp, pct


def test_quantize_and_percent_text_round_half_up() -> None:
    assert v.quantize(Decimal("2.345")) == Decimal("2.35")
    assert v.quantize(Decimal("2.335")) == Decimal("2.34")
    assert v.percent_text(1, 160) == "0.63"
    assert v.percent_text(0, 0) == "0.00"


def test_fragments_state_exact_decimal_division() -> None:
    assert pct("a", "b", "share_pct") == (
        "dec_round(dec_div((a) * 100, b), 2) AS share_pct "
    )
    assert bp("a", "b", "rate_bp", zero=True) == (
        "COALESCE(dec_round(dec_div((a) * 10000, b), 0), 0) AS rate_bp "
    )


def test_collected_pct_exact_half_rounds_up(factory: Cli) -> None:
    make_invoice(factory, amount="160.00")
    factory.ok("invoice pay", key="INV-1", amount="1.00")
    report = factory.ok("report run", name="invoice-collection-by-month", as_of="2026-05-01")
    assert report["rows"][0]["collected_pct"] == "0.63"


def test_defect_bp_exact_half_rounds_up_not_truncated(factory: Cli) -> None:
    produce(factory, 32, defects=1)
    report = factory.ok("report run", name="line-defect-rate", as_of="2026-05-01")
    assert report["rows"][0]["defect_rate_bp"] == "313"
