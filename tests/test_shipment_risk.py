"""Shipment delay-risk mode: empirical distribution and penalty oracle."""

from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from tests.conftest import Cli

ETA = date(2026, 4, 25)
DELAYS = [-3, 0, 2, 5, 9, 14, 21, 30]
# Seeded PO-1: 1000 pieces at 625c, penalty 100bp per late week.
ORDER_VALUE = 625_000
PENALTY_BP = 100
CAP_BP = 1000


def q(value: Fraction, places: str) -> str:
    decimal = Decimal(value.numerator) / Decimal(value.denominator)
    return str(decimal.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def penalty(
    weeks: int, bp: int = PENALTY_BP, cap_bp: int = CAP_BP, value: int = ORDER_VALUE
) -> int:
    """Independent accrual recomputation: capped, exact cents, half-even."""
    uncapped = Fraction(value * bp * weeks, 10_000)
    cap = Fraction(value * cap_bp, 10_000)
    return round(min(uncapped, cap))


def oracle(
    delays: list[int],
    required: date = ETA,
    grace: int = 0,
    bp: int = PENALTY_BP,
    cap_bp: int = CAP_BP,
    value: int = ORDER_VALUE,
) -> dict:
    n = len(delays)
    ordered = sorted(delays)
    deadline = required + timedelta(days=grace)

    def late(delay: int) -> int:
        return max(0, (ETA + timedelta(days=delay) - deadline).days)

    rows = []
    cumulative = 0
    for delay, count in sorted(Counter(delays).items()):
        cumulative += count
        rows.append(
            {
                "delay_days": delay,
                "count": count,
                "probability_pct": q(Fraction(count * 100, n), "0.0001"),
                "cumulative_pct": q(Fraction(cumulative * 100, n), "0.0001"),
                "arrival_date": (ETA + timedelta(days=delay)).isoformat(),
                "late_days": late(delay),
                "late_weeks": math.ceil(late(delay) / 7),
                "penalty_cents": penalty(math.ceil(late(delay) / 7), bp, cap_bp, value),
            }
        )
    mean = Fraction(sum(delays), n)
    variance = sum((Fraction(delay) - mean) ** 2 for delay in delays) / n
    late_count = sum(1 for delay in delays if late(delay) > 0)
    total = sum(penalty(math.ceil(late(delay) / 7), bp, cap_bp, value) for delay in delays)
    return {
        "rows": rows,
        "mean": q(mean, "0.0001"),
        "stddev": str(
            (Decimal(variance.numerator) / Decimal(variance.denominator))
            .sqrt()
            .quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        ),
        "quantiles": {pct: ordered[max(1, math.ceil(pct * n / 100)) - 1] for pct in (50, 80, 90)},
        "late_pct": q(Fraction(late_count * 100, n), "0.0001"),
        "on_time_pct": q(Fraction((n - late_count) * 100, n), "0.0001"),
        "expected_late": q(Fraction(sum(late(delay) for delay in delays), n), "0.0001"),
        "total_penalty": total,
        "expected_penalty": q(Fraction(total, n), "0.01"),
    }


def seed(factory: Cli) -> None:
    factory.shipment_booking()  # BK-1, Oceanic sea, ETA 2026-04-25
    # One active booking per order, so route history rides other POs.
    for code, po, fields in (
        ("BK-2", "PO-2", {"etd": "2026-02-01", "eta": "2026-02-27", "cutoff_date": "2026-01-30"}),
        ("BK-3", "PO-3", {"etd": "2026-03-01", "eta": "2026-03-29", "cutoff_date": "2026-02-27"}),
        (
            "BK-4",
            "PO-4",
            {
                "method": "air",
                "etd": "2026-04-20",
                "eta": "2026-04-24",
                "cutoff_date": "2026-04-19",
            },
        ),
        ("BK-5", "PO-5", {"etd": "2026-05-01", "eta": "2026-05-27", "cutoff_date": "2026-04-29"}),
    ):
        factory.purchase_order(po, quantity=100, ship_date="2026-06-01")
        factory.shipment_booking(code, po_id=po, **fields)
    factory.ok("shipment-booking transition", key="BK-5", to="cancelled")


def risk(factory: Cli, **overrides: object) -> dict:
    fields: dict[str, object] = {
        "as_of": "2026-03-25",
        "mode": "delay-risk",
        "booking": "BK-1",
        "delay_days": ",".join(str(delay) for delay in DELAYS),
    }
    fields.update(overrides)
    # A series starting early needs the --flag=value form, or
    # argparse reads the leading negative as another option.
    delay_days = fields.pop("delay_days")
    return factory.negative("schedule booking-cutoffs", f"--delay-days={delay_days}", **fields)


def test_delay_risk_matches_oracle(factory: Cli) -> None:
    seed(factory)
    result = risk(factory)
    expected = oracle(DELAYS)
    assert result["verdict"] == "delay_risk"
    assert result["mode"] == "delay-risk"
    assert result["booking"] == "BK-1" and result["po"] == "PO-1"
    assert result["carrier"] == "Oceanic" and result["method"] == "sea"
    assert result["eta"] == "2026-04-25" and result["transit_days"] == 26
    assert result["required_date"] == "2026-04-25"
    assert result["required_date_source"] == "eta"
    assert result["history_source"] == "caller_stated"
    assert result["observations"] == 8
    assert result["rows"] == expected["rows"]
    assert result["mean_delay_days"] == expected["mean"] == "9.7500"
    assert result["stddev_delay_days"] == expected["stddev"]
    assert result["median_delay_days"] == expected["quantiles"][50] == 5
    assert result["p80_delay_days"] == expected["quantiles"][80] == 21
    assert result["p90_delay_days"] == expected["quantiles"][90] == 30
    assert result["expected_arrival_p50"] == "2026-04-30"
    assert result["expected_arrival_p90"] == "2026-05-25"
    assert result["earliest_arrival"] == "2026-04-22"
    assert result["latest_arrival"] == "2026-05-25"
    assert result["late_pct"] == expected["late_pct"] == "75.0000"
    assert result["on_time_pct"] == expected["on_time_pct"] == "25.0000"
    assert result["expected_late_days"] == expected["expected_late"]
    assert result["order_value_cents"] == ORDER_VALUE
    assert result["penalty_bp_per_week"] == PENALTY_BP
    assert result["no_penalty_clause"] is False
    assert result["penalty_cap_bp"] == CAP_BP
    assert result["penalty_cap_cents"] == penalty(10_000) == 62_500
    assert result["total_penalty_cents_over_history"] == expected["total_penalty"] == 87_500
    assert result["expected_penalty_cents"] == expected["expected_penalty"] == "10937.50"
    assert result["worst_penalty_cents"] == penalty(5) == 31_250
    assert result["worst_penalty_amount"] == "312.50"
    assert result["p90_penalty_cents"] == 31_250
    assert result["cap_binding_pct"] == "0.0000"
    # Stored route context excludes the subject, other methods and
    # the cancelled booking; transit is promised, not realised.
    assert result["route_history"] == {
        "carrier": "Oceanic",
        "method": "sea",
        "same_route_bookings": 2,
        "same_route_arrived": 0,
        "same_route_sailed": 0,
        "same_route_transit_days_mean": "27.0000",
        "same_route_transit_days_min": 26,
        "same_route_transit_days_max": 28,
        "carrier_bookings": 3,
        "carrier_cancelled": 1,
    }


def test_watch_on_track_and_no_clause(factory: Cli) -> None:
    seed(factory)
    base = {"as_of": "2026-03-25", "mode": "delay-risk", "booking": "BK-1"}
    watch = factory.ok("schedule booking-cutoffs", "--delay-days=-4,-1,0,3,6", **base, grace_days=3)
    assert watch["verdict"] == "delay_watch"
    assert watch["late_pct"] == "20.0000"
    assert watch["rows"] == oracle([-4, -1, 0, 3, 6], grace=3)["rows"]
    assert watch["expected_penalty_cents"] == oracle([-4, -1, 0, 3, 6], grace=3)["expected_penalty"]

    on_track = factory.ok(
        "schedule booking-cutoffs",
        "--delay-days=-5,-2,0,1,2",
        **base,
        grace_days=3,
        required_date="2026-04-28",
    )
    assert on_track["verdict"] == "on_track"
    assert on_track["required_date_source"] == "stated"
    assert on_track["late_pct"] == "0.0000"
    assert on_track["expected_penalty_cents"] == "0.00"

    # A late history on an order with no penalty clause is still
    # delay risk; the exposure is exactly zero, named as no clause.
    factory.purchase_order("PO-9", quantity=500, ship_date="2026-04-10")
    factory.shipment_booking("BK-9", po_id="PO-9")
    no_clause = factory.negative(
        "schedule booking-cutoffs",
        as_of="2026-03-25",
        mode="delay-risk",
        booking="BK-9",
        delay_days="7,14,21",
    )
    assert no_clause["verdict"] == "delay_risk"
    assert no_clause["no_penalty_clause"] is True
    assert no_clause["expected_penalty_cents"] == "0.00"
    assert no_clause["worst_penalty_cents"] == 0


def test_cap_binds_expected_penalty(factory: Cli) -> None:
    seed(factory)
    factory.ok("settings set", key="penalty_cap_bp", value="150")
    result = risk(factory, delay_days="30,60,90")
    expected = oracle([30, 60, 90], cap_bp=150)
    assert result["penalty_cap_bp"] == 150
    assert result["penalty_cap_cents"] == 9_375
    assert result["rows"] == expected["rows"]
    assert result["expected_penalty_cents"] == expected["expected_penalty"] == "9375.00"
    assert result["cap_binding_pct"] == "100.0000"


def test_cutoff_mode_unchanged_refusals_and_no_writes(factory: Cli) -> None:
    seed(factory)
    plain = factory.negative("schedule booking-cutoffs", as_of="2026-03-25")
    assert plain["verdict"] == "cutoff_missed_present"
    assert plain["active_bookings"] == 4
    assert plain["cutoff_missed"] == 2
    assert "mode" not in plain and "rows" in plain

    base: dict[str, object] = {
        "as_of": "2026-03-25",
        "mode": "delay-risk",
        "booking": "BK-1",
        "delay_days": "0,3,9",
    }
    cases = [
        ({"delay_days": ""}, 2, "missing_series"),
        ({"delay_days": "0,3"}, 2, "out_of_range"),
        ({"delay_days": "0,,9"}, 2, "bad_series"),
        ({"delay_days": "0,3,999"}, 2, "out_of_range"),
        ({"delay_days": "0,3,soon"}, 2, "bad_integer"),
        ({"grace_days": 91}, 2, "out_of_range"),
        ({"horizon_days": 7}, 2, "horizon_requires_cutoff_mode"),
        ({"booking": "BK-GHOST"}, 1, "not_found"),
        ({"booking": "BK-5"}, 1, "booking_cancelled"),
        ({"required_date": "25-04-2026"}, 2, "bad_date"),
    ]
    for override, expect, error in cases:
        factory.refused(
            "schedule booking-cutoffs", expect=expect, error=error, **{**base, **override}
        )
    factory.refused(
        "schedule booking-cutoffs",
        as_of="2026-03-25",
        delay_days="0,3,9",
        expect=2,
        error="delay_requires_mode",
    )
    factory.refused(
        "schedule booking-cutoffs", as_of="2026-03-25", mode="guess", expect=2, error="bad_choice"
    )
    # Refusals and the risk read write nothing.
    assert risk(factory)["verdict"] == "delay_risk"
    after = factory.negative("schedule booking-cutoffs", as_of="2026-03-25")
    assert after == plain
