"""Round-6 dogfood: new boards, calculators and reports, one story.

The seeded order is half produced and half packed when the round-6
boards judge it: cumulative capacity says the remaining sewing fits
the ship week, defect escapes price the unsampled packed remainder,
and packing integrity flags the overweight carton -- three boards,
one underlying state, no contradictions. The new calculator
families then price the same factory in isolation, and the second
insight family reports the same rows back.
"""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, accept_final, inspect_roll_ok, pack, produce

from stitchledger.engine import run_calc


def _half_produced_order(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-30")
    accept_final(factory)
    pack(factory, 500)


def test_round6_boards_agree_on_half_produced_order(factory: Cli) -> None:
    _half_produced_order(factory)

    # Remaining work 500 pieces * 12.5 SMV = 6250 minutes against
    # five business days * 9600 pooled minutes in the ship week.
    profile = factory.ok("schedule capacity-profile", as_of="2026-03-30", horizon_weeks=1)
    assert profile["verdict"] == "feasible_profile"
    assert profile["total_remaining_minutes"] == "6250.00"
    (week,) = profile["rows"]
    assert week["orders"] == ["PO-1"]
    assert week["cumulative_capacity_minutes"] == "48000.00"
    assert week["cumulative_load_pct"] == "13.02"
    assert week["state"] == "feasible"

    # Accepted final sampled 80 with 3 defects: 3.75% applied to
    # 500 packed less 80 sampled leaves 15.75 expected escapes.
    escapes = factory.negative("quality defect-escapes", as_of="2026-03-30")
    assert escapes["verdict"] == "escape_risk_present"
    assert escapes["total_expected_escapes"] == "15.75"
    (escape_row,) = escapes["rows"]
    assert escape_row["packed"] == 500
    assert escape_row["sampled"] == 80
    assert escape_row["unsampled_packed"] == 420
    assert escape_row["state"] == "escape_risk"

    # The seeded carton grosses 420 kg, far over the 25 kg cap:
    # half packed is progress, overweight is an integrity issue.
    integrity = factory.negative("planning packing-integrity", as_of="2026-03-30")
    assert integrity["verdict"] == "integrity_issues"
    (packing_row,) = integrity["rows"]
    assert packing_row["ordered_pieces"] == 1000
    assert packing_row["packed_pieces"] == 500
    assert packing_row["packed_pct"] == "50.00"
    assert packing_row["overweight_cartons"] == 1
    assert packing_row["gross_kg"] == "420.000"
    assert packing_row["state"] == "integrity_issue"


def test_round6_reports_read_the_same_rows(factory: Cli) -> None:
    _half_produced_order(factory)
    factory.cost_actual(category="fabric", amount_cents="4500.00", recorded_date="2026-03-10")
    factory.cost_actual(category="labour", amount_cents="1500.00", recorded_date="2026-03-11")

    cost = factory.ok("report run", name="cost-actual-per-piece-by-order", as_of="2026-03-30")
    cost_row = next(item for item in cost["rows"] if item["po"] == "PO-1")
    assert cost_row["actual_cents"] == 600000
    assert cost_row["cents_per_piece"] == "600.00"

    productivity = factory.ok(
        "report run", name="production-operator-hour-productivity", as_of="2026-03-30"
    )
    line_row = next(item for item in productivity["rows"] if item["line"] == "L-1")
    assert line_row["produced"] == 500
    assert line_row["operator_hours"] > 0

    labels = factory.ok("report run", name="label-serial-span-by-order", as_of="2026-03-30")
    assert labels["total"] == 0  # no label batches seeded: empty, not an error
    assert labels["rows"] == []


def test_cutting_stock_board_on_inspected_rolls(factory: Cli) -> None:
    for code, metres in (("R-A", "62"), ("R-B", "55"), ("R-C", "45"), ("R-D", "40")):
        factory.fabric_roll(code, shade_lot="S1", length_m=metres, received_date="2026-01-10")
        inspect_roll_ok(factory, code, metres)
    payload = factory.ok(
        "fabric cutting-stock-plan",
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=10,
    )
    assert payload["lays_planned"] == 10
    assert payload["shortfall_lays"] == 0
    assert payload["verdict"] == "covered"
    assert payload["method"] == "exact_search"
    assert payload["stranded_m"] == "0"
    assert payload["reusable_m"] == "62"
    cuts = {row["roll"]: row for row in payload["rolls"]}
    assert cuts["R-A"]["lays"] == 5
    assert cuts["R-B"]["lays"] == 4
    assert cuts["R-C"]["lays"] == 1


def test_round6_calculator_families_price_the_factory() -> None:
    warehouse = run_calc(
        "trailer-cube-utilisation",
        {
            "trailer_cbm": "67.7",
            "carton_cbm": "0.096",
            "cartons": "600",
            "carton_kg": "12",
            "payload_kg": "24000",
        },
    )
    assert warehouse["verdict"] == "cube_limited"
    assert warehouse["cube_utilisation_pct"] == Decimal("85.08")

    merchandising = run_calc(
        "promotional-lift-margin",
        {
            "price_cents": "2000",
            "cost_cents": "900",
            "discount_bp": "2000",
            "base_units": "1000",
            "lift_bp": "5000",
        },
    )
    assert merchandising["verdict"] == "promo_dilutive"
    assert merchandising["required_lift_pct"] == Decimal("57.14")

    social = run_calc(
        "living-wage-gap",
        {"monthly_wage_cents": "18000", "living_wage_cents": "22000", "workers": "500"},
    )
    assert social["verdict"] == "below_living_wage"
    assert social["monthly_cost_to_close_cents"] == 2000000

    textile = run_calc(
        "fabric-gsm-construction", {"epi": "100", "ppi": "80", "warp_ne": "30", "weft_ne": "30"}
    )
    assert textile["group"] == "production"
    # 23.25 * 1.05 crimp * (100/30 + 80/30) = 146.475 GSM.
    assert textile["gsm"] == Decimal("146.48")
    assert textile["verdict"] == "medium"

    testing = run_calc(
        "dimensional-change",
        {
            "length_before_cm": "50",
            "length_after_cm": "48.5",
            "width_before_cm": "50",
            "width_after_cm": "49",
        },
    )
    assert testing["group"] == "quality"
    assert testing["length_change_pct"] == Decimal("-3.00")
    assert testing["width_change_pct"] == Decimal("-2.00")
    assert testing["verdict"] == "within_tolerance"


def test_exact_decimal_aggregate_report(factory: Cli) -> None:
    # BOM material cost multiplies consumption by unit cost in exact
    # Decimal SQL; a REAL aggregate would drift the cents.
    payload = factory.ok("report run", name="bom-cost-by-style", as_of="2026-03-30")
    assert payload["total"] >= 1
    for row in payload["rows"]:
        for value in row.values():
            assert not isinstance(value, float), row
