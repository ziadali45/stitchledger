"""Composite order-risk simulation over the seeded factory.

The oracle below restates the stated weights in Decimal from the
seeded inputs alone; it never imports the scoring code, so a drift
in either the weights or the aggregates fails against arithmetic
the test owns.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from tests.conftest import Cli, produce


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _oracle(
    *,
    days_to_ship: int,
    produced: int,
    quantity: int,
    overdue_cents: int,
    billed_cents: int,
    lc_overdue_bp: int,
    defects: int,
    rejected: int,
    closed: int,
    shock_bp: int = 0,
) -> dict[str, str]:
    pressure = (
        Decimal(1)
        if days_to_ship <= 0
        else max(Decimal(0), Decimal(30 - days_to_ship) / 30)
    )
    late = _q(20 * pressure + 15 * Decimal(quantity - produced) / quantity)
    payment = _q(
        20 * Decimal(overdue_cents) / billed_cents
        + 10 * Decimal(lc_overdue_bp) / 10_000
    )
    rate = Decimal(defects) / produced + Decimal(shock_bp) / 10_000
    quality = _q(
        15 * min(rate, Decimal("0.10")) / Decimal("0.10")
        + 10 * Decimal(rejected) / closed
    )
    return {
        "late": str(late),
        "payment": str(payment),
        "quality": str(quality),
        "composite": str(late + payment + quality),
    }


def _seed_risky(factory: Cli) -> None:
    # 400 of 1000 produced at a 5% defect rate; one lot rejected of
    # two closed; buyer billed 400000c with 100000c already overdue
    # and 300000c falling due inside the simulated delay; a pending
    # 20% LC milestone already past due.
    produce(factory, 400, defects=20)
    for code, defects in (("INS-1", 20), ("INS-2", 0)):
        factory.inspection(code, aql="2.5")
        factory.ok(
            "inspection result",
            key=code,
            defects_found=defects,
            inspector="Nadia",
            inspected_date="2026-03-22",
        )
    factory.invoice(
        "INV-1", amount_cents="1000.00", issued_date="2026-02-01", due_date="2026-03-01"
    )
    factory.invoice(
        "INV-2", amount_cents="3000.00", issued_date="2026-03-05", due_date="2026-04-05"
    )
    factory.lc_milestone("LC-1", name="sight", pct_bp=2000, due_date="2026-03-01")


def test_risk_simulation_matches_oracle_under_shock(factory: Cli) -> None:
    _seed_risky(factory)
    payload = factory.negative(
        "planning order-risk",
        as_of="2026-03-25",
        risk=True,
        delay_days=14,
        defect_rate_shock_bp=250,
    )
    # Base board and verdict are the leaf's own, unchanged by --risk.
    assert payload["verdict"] == "watch_present"
    sim = payload["risk_simulation"]
    assert sim["simulation"] is True
    assert sim["horizon"] == "2026-04-08"
    assert sim["weights"] == {"late": "45", "payment": "30", "quality": "25"}
    (row,) = sim["rows"]
    assert row["po"] == "PO-1"
    assert row["days_to_ship"] == 7
    assert row["baseline"] == _oracle(
        days_to_ship=7,
        produced=400,
        quantity=1000,
        overdue_cents=100_000,
        billed_cents=400_000,
        lc_overdue_bp=2000,
        defects=20,
        rejected=1,
        closed=2,
    )
    assert row["baseline"] == {
        "late": "24.33",
        "payment": "7.00",
        "quality": "12.50",
        "composite": "43.83",
    }
    assert row["baseline_band"] == "steady"
    # Fourteen days on: ship date passed, INV-2 overdue too, defect
    # rate shocked from 5% to 7.5%.
    assert row["simulated"] == _oracle(
        days_to_ship=-7,
        produced=400,
        quantity=1000,
        overdue_cents=400_000,
        billed_cents=400_000,
        lc_overdue_bp=2000,
        defects=20,
        rejected=1,
        closed=2,
        shock_bp=250,
    )
    assert row["simulated"]["composite"] == "67.25"
    assert row["simulated_band"] == "watch"
    assert row["delta"] == "23.42"
    # Payment is worst by share of its own weight (22/30).
    assert row["driver"] == "payment"
    assert row["payment_evidence"] is True
    assert row["quality_evidence"] is True
    assert row["order_value_cents"] == 625_000
    assert row["at_risk_cents"] == 420_313
    assert sim["verdict"] == "composite_watch_present"
    assert sim["watch"] == 1
    assert sim["mean_simulated_composite"] == "67.25"
    assert sim["at_risk_cents_by_currency"] == {"USD": 420_313}
    # A simulation writes nothing: the same answer twice, and the
    # invoice ledger it read is untouched.
    again = factory.negative(
        "planning order-risk",
        as_of="2026-03-25",
        risk=True,
        delay_days=14,
        defect_rate_shock_bp=250,
    )
    assert again == payload
    assert factory.ok("invoice list", limit=50)["total"] == 2


def test_risk_simulation_steady_without_payment_evidence(factory: Cli) -> None:
    produce(factory, 1000)
    factory.carton(quantity=1000, gross_weight_kg="210")
    payload = factory.ok("planning order-risk", as_of="2026-02-01", risk=True)
    sim = payload["risk_simulation"]
    (row,) = sim["rows"]
    assert row["simulated"] == {
        "late": "0.00",
        "payment": "0.00",
        "quality": "0.00",
        "composite": "0.00",
    }
    assert row["driver"] == "none"
    # No invoice or LC record: zero payment points are absence of
    # evidence, and the row says so instead of implying promptness.
    assert row["payment_evidence"] is False
    assert row["quality_evidence"] is True
    assert sim["verdict"] == "composite_steady"
    assert sim["at_risk_cents_by_currency"] == {"USD": 0}


def test_risk_terms_refuse_without_switch_and_out_of_range(factory: Cli) -> None:
    plain = factory.negative("planning order-risk", as_of="2026-02-01")
    assert "risk_simulation" not in plain
    refused = factory.refused(
        "planning order-risk", as_of="2026-03-25", delay_days=7, expect=2
    )
    assert refused["error"] == "risk_terms_without_risk"
    refused = factory.refused(
        "planning order-risk",
        as_of="2026-03-25",
        risk=True,
        defect_rate_shock_bp=10_001,
        expect=2,
    )
    assert refused["error"] == "out_of_range"
