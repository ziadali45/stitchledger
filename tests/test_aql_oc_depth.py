"""AQL operating-characteristic outcomes against exact oracles.

Expected values are recomputed here from math.comb in rational
arithmetic -- the binomial and hypergeometric tails, rectifying
AOQ/ATI -- never copied from the implementation's output.
"""

from __future__ import annotations

import sqlite3
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from math import comb

import pytest
from tests.conftest import Cli


def _render(value: Fraction, places: str) -> str:
    with localcontext() as context:
        context.prec = 60
        rendered = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(
            Decimal(places), rounding=ROUND_HALF_UP
        )
    return str(abs(rendered) if rendered == 0 else rendered)


def _binomial_pa(sample: int, accept: int, rate_pct: str) -> Fraction:
    p = Fraction(Decimal(rate_pct)) / 100
    return sum(
        Fraction(comb(sample, k)) * p**k * (1 - p) ** (sample - k) for k in range(accept + 1)
    )


def _hypergeometric(
    lot: int, sample: int, accept: int, defectives: int
) -> tuple[Fraction, Fraction]:
    """(acceptance probability, expected escaped defectives) for a finite lot."""
    total = comb(lot, sample)
    outcomes = [
        comb(defectives, k) * comb(lot - defectives, sample - k)
        for k in range(max(0, sample - (lot - defectives)), min(accept, defectives, sample) + 1)
    ]
    escaped = sum(
        ways * (defectives - k)
        for k, ways in enumerate(
            outcomes, start=max(0, sample - (lot - defectives))
        )
    )
    return Fraction(sum(outcomes), total), Fraction(escaped, total)


def _assert_binomial_row(row: dict, lot: int, sample: int, accept: int, rate: str) -> Fraction:
    pa = _binomial_pa(sample, accept, rate)
    escaped = pa * Fraction(Decimal(rate)) / 100 * (lot - sample)
    assert row["defect_rate_pct"] == rate
    assert row["acceptance_probability"] == _render(pa, "0.000001")
    assert row["aoq_pct"] == _render(escaped * 100 / lot, "0.000001")
    assert row["average_total_inspection"] == _render(
        sample + (1 - pa) * (lot - sample), "0.0001"
    )
    assert row["expected_escaped_defectives"] == _render(escaped, "0.0001")
    assert row["screening_share_pct"] == _render((1 - pa) * 100, "0.0001")
    return pa


def test_binomial_oc_risks_rectifying_and_compare(factory: Cli) -> None:
    with sqlite3.connect(factory.db_path) as conn:
        before = conn.execute("SELECT COUNT(*) FROM inspections").fetchone()[0]
    payload = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        compare_plan="125:10",
    )
    with sqlite3.connect(factory.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM inspections").fetchone()[0] == before

    assert payload["verdict"] == "risk_exceeded"
    assert payload["model"] == "binomial"
    assert "binomial tail" in payload["model_basis"]
    assert payload["reject_no"] == 8
    assert payload["discrimination_ratio"] == "4.0000"

    producer_pa = _binomial_pa(80, 7, "2.5")
    consumer_pa = _binomial_pa(80, 7, "10")
    assert payload["producer_point"] == {
        "defect_rate_pct": "2.5",
        "acceptance_probability": _render(producer_pa, "0.000001"),
        "producer_risk_pct": _render((1 - producer_pa) * 100, "0.0001"),
        "risk_limit_pct": "5.00",
    }
    assert payload["consumer_point"]["consumer_risk_pct"] == _render(
        consumer_pa * 100, "0.0001"
    )
    # Consumer risk at the LTPD is what breaks the ten percent limit.
    assert consumer_pa * 100 > 10
    assert (1 - producer_pa) * 100 <= 5

    assert [row["defect_rate_pct"] for row in payload["rows"]] == ["1", "2.5", "5", "10"]
    for row, rate in zip(payload["rows"], ["1", "2.5", "5", "10"], strict=True):
        pa = _assert_binomial_row(row, 1000, 80, 7, rate)
        compare_pa = _binomial_pa(125, 10, rate)
        assert row["compare_acceptance_probability"] == _render(compare_pa, "0.000001")
        assert row["acceptance_delta"] == _render(compare_pa - pa, "0.000001")
        compare_escaped = compare_pa * Fraction(Decimal(rate)) / 100 * (1000 - 125)
        assert row["compare_aoq_pct"] == _render(compare_escaped * 100 / 1000, "0.000001")
        assert row["compare_average_total_inspection"] == _render(
            125 + (1 - compare_pa) * (1000 - 125), "0.0001"
        )

    compare = payload["compare_plan"]
    alt_producer = (1 - _binomial_pa(125, 10, "2.5")) * 100
    alt_consumer = _binomial_pa(125, 10, "10") * 100
    assert compare["producer_risk_pct"] == _render(alt_producer, "0.0001")
    assert compare["consumer_risk_pct"] == _render(alt_consumer, "0.0001")
    assert compare["producer_risk_delta_pct"] == _render(
        alt_producer - (1 - producer_pa) * 100, "0.0001"
    )
    assert compare["consumer_risk_delta_pct"] == _render(
        alt_consumer - consumer_pa * 100, "0.0001"
    )
    # Both risks fall under the larger sample: dominance, not a trade.
    assert compare["risk_dominance"] == "dominates"
    assert compare["balanced"] is False


def test_balanced_plan_answers_zero(factory: Cli) -> None:
    payload = factory.ok(
        "quality aql-oc", lot_size=3200, sample_size=200, accept_no=14
    )
    assert payload["verdict"] == "plan_balanced"
    assert payload["compare_plan"] is None
    assert payload["producer_point"]["producer_risk_pct"] == _render(
        (1 - _binomial_pa(200, 14, "2.5")) * 100, "0.0001"
    )
    assert payload["consumer_point"]["consumer_risk_pct"] == _render(
        _binomial_pa(200, 14, "10") * 100, "0.0001"
    )
    assert Decimal(payload["consumer_point"]["consumer_risk_pct"]) <= Decimal("10")


def test_compare_smaller_sample_is_a_trade_off(factory: Cli) -> None:
    payload = factory.negative(
        "quality aql-oc",
        lot_size=1000,
        sample_size=80,
        accept_no=7,
        defect_rates_pct="5",
        compare_plan="50:7",
    )
    compare = payload["compare_plan"]
    # Same accept number on a smaller sample: producer risk falls,
    # consumer risk rises sharply -- the simulation names the trade.
    assert Decimal(compare["producer_risk_delta_pct"]) < 0
    assert Decimal(compare["consumer_risk_delta_pct"]) > 0
    assert compare["risk_dominance"] == "trade_off"


def test_hypergeometric_finite_lot_exact(factory: Cli) -> None:
    payload = factory.negative(
        "quality aql-oc",
        lot_size=200,
        sample_size=32,
        accept_no=3,
        defect_rates_pct="10,2.5",
        model="hypergeometric",
    )
    assert payload["model"] == "hypergeometric"
    assert "without replacement" in payload["model_basis"]
    # Rows come back in ascending rate order however they were stated.
    for row, defectives in zip(payload["rows"], [5, 20], strict=True):
        pa, escaped = _hypergeometric(200, 32, 3, defectives)
        assert row["acceptance_probability"] == _render(pa, "0.000001")
        assert row["aoq_pct"] == _render(escaped * 100 / 200, "0.000001")
        assert row["expected_escaped_defectives"] == _render(escaped, "0.0001")
        assert row["average_total_inspection"] == _render(
            32 + (1 - pa) * (200 - 32), "0.0001"
        )
    # Sampling a sixth of the lot without replacement is not the
    # binomial curve: the finite-lot correction moves acceptance.
    pa_hyper, _ = _hypergeometric(200, 32, 3, 20)
    assert pa_hyper != _binomial_pa(32, 3, "10")


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"lot_size": 100, "sample_size": 101, "accept_no": 1}, "sample_exceeds_lot"),
        ({"lot_size": 1000, "sample_size": 80, "accept_no": 81}, "accept_exceeds_sample"),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7, "aql_pct": "10",
             "ltpd_pct": "10"},
            "ltpd_not_above_aql",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7, "model": "poisson"},
            "bad_choice",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "defect_rates_pct": "2.5,2.50"},
            "duplicate_defect_rate",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "defect_rates_pct": "2.5,,5"},
            "bad_defect_rates",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "defect_rates_pct": "101"},
            "out_of_range",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "compare_plan": "125-10"},
            "bad_compare_plan",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "compare_plan": "1001:10"},
            "sample_exceeds_lot",
        ),
        (
            {"lot_size": 1000, "sample_size": 80, "accept_no": 7,
             "compare_plan": "125:126"},
            "accept_exceeds_sample",
        ),
        # 1% of a 250-piece lot is 2.5 defectives: the hypergeometric
        # model refuses to round the stated lot into a different one.
        (
            {"lot_size": 250, "sample_size": 32, "accept_no": 3,
             "defect_rates_pct": "1", "aql_pct": "2", "ltpd_pct": "10",
             "model": "hypergeometric"},
            "noninteger_lot_defectives",
        ),
    ],
)
def test_oc_refusals(factory: Cli, fields: dict, code: str) -> None:
    factory.refused("quality aql-oc", expect=2, error=code, **fields)
