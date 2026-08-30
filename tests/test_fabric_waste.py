"""Fabric-waste mode of planning cut-efficiency: waste priced exact.

Hand oracles: the seeded style ST-100 prices fabric at 200 cents/m
(BOM 1.20 m/garment, 300 bp wastage, so a 1.2360 m allowance) and
the seeded lay CP-1 is a 6.5 m marker over 80 plies at 8200 bp for
1000 pieces: gross 520 m, useful 426.4 m, waste 93.6 m.
"""

from __future__ import annotations

from tests.conftest import Cli, cut_plan

AS_OF = "2026-03-20"


def _waste(factory: Cli, **fields: object) -> dict:
    return factory.negative("planning cut-efficiency", as_of=AS_OF, mode="fabric_waste", **fields)


def _second_style(factory: Cli) -> None:
    """ST-200: 300 cents/m fabric, CP-2 gross 1000 m at 7000 bp."""
    factory.style("ST-200", name="Work jacket", category="outerwear")
    factory.purchase_order("PO-2", style_id="ST-200", quantity=500)
    factory.create(
        "bom-line",
        style_id="ST-200",
        item_kind="fabric",
        item_code="FAB-2",
        consumption="2.00",
        wastage_bp=0,
        unit_cost_cents="3.00",
    )
    factory.cut_plan(
        "CP-2", po_id="PO-2", marker_length_m="10", plies=100, efficiency_bp=7000, planned_qty=500
    )


def test_seeded_marker_waste_and_saving_exact(factory: Cli) -> None:
    cut_plan(factory)
    payload = _waste(factory)
    # Saving to the 8500 bp target: 520 x 300/8500 = 18.3529 m,
    # at 200 cents/m = 3670.59 -> 3671 cents, rounded once.
    assert payload["verdict"] == "fabric_waste_opportunity"
    assert payload["mode"] == "fabric_waste"
    assert payload["target_efficiency_bp"] == 8500
    assert payload["gross_m"] == "520.0000"
    assert payload["useful_m"] == "426.4000"
    assert payload["waste_m"] == "93.6000"
    assert payload["waste_pct"] == "18.00"
    assert payload["weighted_efficiency_bp"] == "8200.00"
    assert payload["waste_cost_cents"] == 18720
    assert payload["saving_m"] == "18.3529"
    assert payload["priced_saving_m"] == "18.3529"
    assert payload["saving_cents"] == 3671
    assert payload["saving_pct_of_waste_cost"] == "19.61"
    assert payload["below_target_plans"] == 1
    assert payload["largest_saving_marker"] == "CP-1"
    assert payload["worst_efficiency_marker"] == "CP-1"
    assert payload["pareto_styles"] == ["ST-100"]
    (row,) = payload["rows"]
    assert row["rank"] == 1
    assert row["state"] == "below_target"
    assert row["fabric_price_cents_per_m"] == "200.0000"
    assert row["waste_cost_cents"] == 18720
    assert row["saving_cents"] == 3671
    assert row["saving_share_pct"] == "100.00"
    assert row["saving_cents_per_garment"] == "3.6706"
    assert row["marker_m_per_garment"] == "0.5200"
    assert row["bom_allowance_m_per_garment"] == "1.2360"
    assert row["allowance_variance_pct"] == "-57.93"
    assert row["over_allowance"] is False
    (style,) = payload["styles"]
    assert style["style"] == "ST-100"
    assert style["saving_cents"] == 3671
    assert style["cumulative_share_pct"] == "100.00"


def test_two_styles_rank_roll_up_and_pareto(factory: Cli) -> None:
    cut_plan(factory)
    _second_style(factory)
    payload = _waste(factory)
    # CP-2 saving: 1000 x 1500/8500 = 176.4706 m at 300 = 52941
    # cents; with CP-1's 3671 the priced saving is 56612 cents.
    assert payload["gross_m"] == "1520.0000"
    assert payload["waste_m"] == "393.6000"
    assert payload["waste_pct"] == "25.89"
    assert payload["weighted_efficiency_bp"] == "7410.53"
    assert payload["waste_cost_cents"] == 108720
    assert payload["saving_m"] == "194.8235"
    assert payload["saving_cents"] == 56612
    assert payload["planned_pieces"] == 1500
    assert payload["largest_saving_marker"] == "CP-2"
    assert payload["worst_efficiency_marker"] == "CP-2"
    assert payload["pareto_styles"] == ["ST-200"]
    first, second = payload["rows"]
    assert (first["cut_plan"], first["rank"]) == ("CP-2", 1)
    assert first["saving_cents"] == 52941
    assert first["saving_share_pct"] == "93.52"
    assert first["saving_cents_per_garment"] == "105.8824"
    assert first["allowance_variance_pct"] == "0.00"
    assert (second["cut_plan"], second["rank"]) == ("CP-1", 2)
    assert second["saving_share_pct"] == "6.48"
    styles = payload["styles"]
    assert [s["style"] for s in styles] == ["ST-200", "ST-100"]
    assert styles[0]["cumulative_share_pct"] == "93.52"
    assert styles[1]["cumulative_share_pct"] == "100.00"
    # Top truncates rows only; totals still foot over both markers.
    topped = _waste(factory, top=1)
    assert [r["cut_plan"] for r in topped["rows"]] == ["CP-2"]
    assert topped["omitted_plans"] == 1
    assert topped["omitted_saving_cents"] == 3671
    assert topped["saving_cents"] == 56612
    # The style filter answers for one style alone.
    only = _waste(factory, style_code="ST-100")
    assert only["saving_cents"] == 3671
    assert [r["cut_plan"] for r in only["rows"]] == ["CP-1"]


def test_blended_fabric_price_is_consumption_weighted(factory: Cli) -> None:
    factory.create(
        "bom-line",
        item_kind="fabric",
        item_code="FAB-9",
        consumption="0.60",
        wastage_bp=300,
        unit_cost_cents="5.00",
    )
    cut_plan(factory)
    payload = _waste(factory)
    # (1.20x200 + 0.60x500) / 1.80 = 300 cents/m exactly; waste
    # 93.6 m costs 28080, saving 18.3529 m is 5505.88 -> 5506.
    (row,) = payload["rows"]
    assert row["fabric_codes"] == ["FAB-1", "FAB-9"]
    assert row["fabric_price_cents_per_m"] == "300.0000"
    assert row["bom_allowance_m_per_garment"] == "1.8540"
    assert payload["waste_cost_cents"] == 28080
    assert payload["saving_cents"] == 5506


def test_meets_target_and_materiality_floor_are_minimal(factory: Cli) -> None:
    cut_plan(factory, efficiency_bp=9000)
    payload = factory.ok("planning cut-efficiency", as_of=AS_OF, mode="fabric_waste")
    assert payload["verdict"] == "fabric_waste_minimal"
    assert payload["saving_cents"] == 0
    assert payload["meets_target_plans"] == 1
    assert payload["rows"][0]["state"] == "meets_target"
    assert payload["largest_saving_marker"] is None
    # A real saving under the stated floor is minimal, not hidden.
    cut_plan(factory, "CP-2", efficiency_bp=7000)
    floored = factory.ok(
        "planning cut-efficiency", as_of=AS_OF, mode="fabric_waste", min_saving_cents=10**9
    )
    assert floored["verdict"] == "fabric_waste_minimal"
    assert floored["saving_cents"] > 0


def test_unpriced_style_states_metres_not_cents(factory: Cli) -> None:
    factory.style("ST-300", name="Uncosted coat", category="outerwear")
    factory.purchase_order("PO-3", style_id="ST-300", quantity=100)
    factory.cut_plan(
        "CP-3", po_id="PO-3", marker_length_m="10", plies=10, efficiency_bp=7000, planned_qty=100
    )
    payload = _waste(factory)
    # Gross 100 m, waste 30 m, saving 100 x 1500/8500 = 17.6471 m;
    # no fabric BOM, so no price and no cents are invented.
    assert payload["verdict"] == "fabric_waste_unpriced"
    assert payload["unpriced_styles"] == ["ST-300"]
    assert payload["unpriced_plans"] == 1
    assert payload["waste_m"] == "30.0000"
    assert payload["saving_m"] == "17.6471"
    assert payload["priced_saving_m"] == "0.0000"
    assert payload["saving_cents"] == 0
    (row,) = payload["rows"]
    assert row["state"] == "unpriced"
    assert row["unpriced_reason"] == "no_fabric_bom"
    assert row["rank"] is None
    assert row["saving_cents"] is None
    assert row["below_target"] is True
    assert payload["styles"][0]["saving_cents"] is None


def test_exclusions_unmeasured_and_over_allowance(factory: Cli) -> None:
    # 20 m x 80 plies = 1600 m for 1000 pieces: 1.6000 m/garment
    # against the 1.2360 allowance is +29.45%, over allowance.
    cut_plan(factory, marker_length_m="20")
    cut_plan(factory, "CP-2", efficiency_bp=0)
    factory.cut_plan("CP-3", marker_length_m="6.5", plies=80, efficiency_bp=7000, planned_qty=100)
    factory.ok("cut-plan transition", key="CP-3", to="cancelled")
    factory.purchase_order("PO-9", quantity=10)
    factory.ok("purchase-order transition", key="PO-9", to="cancelled")
    factory.cut_plan(
        "CP-4", po_id="PO-9", marker_length_m="6.5", plies=80, efficiency_bp=7000, planned_qty=10
    )
    payload = _waste(factory)
    assert payload["cancelled_plans"] == 1
    assert payload["cancelled_po_plans"] == 1
    assert payload["unmeasured_plans"] == 1
    assert payload["measured_plans"] == 1
    assert payload["gross_m"] == "1600.0000"
    assert payload["over_allowance_plans"] == 1
    measured, unmeasured = payload["rows"]
    assert measured["allowance_variance_pct"] == "29.45"
    assert measured["over_allowance"] is True
    assert unmeasured["state"] == "unmeasured"
    assert unmeasured["waste_m"] is None
    assert unmeasured["rank"] is None
    # The status filter counts what it leaves out.
    cutting = factory.ok(
        "planning cut-efficiency", as_of=AS_OF, mode="fabric_waste", status="cutting"
    )
    assert cutting["verdict"] == "fabric_waste_no_plans"
    assert cutting["filtered_plans"] == 2
    assert cutting["rows"] == []


def test_no_plans_and_default_mode_unchanged(factory: Cli) -> None:
    payload = factory.ok("planning cut-efficiency", as_of=AS_OF, mode="fabric_waste")
    assert payload["verdict"] == "fabric_waste_no_plans"
    assert payload["rows"] == []
    assert payload["saving_cents"] == 0
    cut_plan(factory)
    board = factory.ok("planning cut-efficiency", as_of=AS_OF)
    assert board["verdict"] == "markers_efficient"
    assert "mode" not in board


def test_refusals_name_the_bad_parameter(factory: Cli) -> None:
    cut_plan(factory)
    factory.refused("planning cut-efficiency", as_of=AS_OF, mode="waste", error="bad_requirement")
    factory.refused(
        "planning cut-efficiency", as_of=AS_OF, target_efficiency_bp=8000, error="bad_requirement"
    )
    factory.refused(
        "planning cut-efficiency",
        as_of=AS_OF,
        mode="fabric_waste",
        status="done",
        error="bad_requirement",
    )
    factory.refused(
        "planning cut-efficiency",
        as_of=AS_OF,
        mode="fabric_waste",
        target_efficiency_bp=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "planning cut-efficiency",
        as_of=AS_OF,
        mode="fabric_waste",
        target_efficiency_bp=10001,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "planning cut-efficiency",
        as_of=AS_OF,
        mode="fabric_waste",
        style_code="ST-404",
        error="not_found",
    )
