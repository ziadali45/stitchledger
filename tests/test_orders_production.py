"""Order matrix/cost/TNA and production WIP/efficiency outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def make_bundle(cli: Cli, code: str = "BND-1", quantity: int = 50) -> dict:
    cli.ok(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        efficiency_bp=8200,
        planned_qty=1000,
    )
    return cli.ok(
        "bundle create", code=code, cut_plan_id="CP-1", colour="navy", size="M", quantity=quantity
    )


def test_matrix_balanced_for_seeded_order(factory: Cli) -> None:
    check = factory.ok("purchase-order matrix-check", key="PO-1")
    assert check == {
        "po": "PO-1",
        "ordered": 1000,
        "matrix_total": 1000,
        "lines": 3,
        "variance": 0,
        "balanced": True,
    }


def test_matrix_imbalance_reports_variance_and_exit_1(factory: Cli) -> None:
    factory.ok("po-line create", po_id="PO-1", colour="black", size="M", quantity=25)
    code, payload, _ = factory.run("purchase-order matrix-check", key="PO-1")
    assert code == 1
    assert payload["balanced"] is False
    assert payload["variance"] == 25
    assert payload["matrix_total"] == 1025


def test_style_cost_rollup_exact_decimal(factory: Cli) -> None:
    cost = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8, overhead_bp=1000)
    # Fabric 1.20 m + 3% wastage at 200c = 247.20; label 10c.
    assert cost["material_cents"] == "257.20"
    # SMV 12.5 minutes at 8c = 100c labour.
    assert cost["labour_cents"] == "100.00"
    assert cost["overhead_cents"] == "35.72"
    assert cost["total_cost_cents"] == 393
    assert cost["total_cost_usd"] == "3.93"
    assert cost["target_cost_cents"] == 450
    assert cost["variance_cents"] == -57
    items = {row["item_code"]: row for row in cost["rows"]}
    assert items["FAB-1"]["cost_cents"] == "247.20"
    assert items["LBL-1"]["cost_cents"] == "10.00"


def test_style_cost_without_overhead(factory: Cli) -> None:
    cost = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8, overhead_bp=0)
    assert cost["overhead_cents"] == "0.00"
    assert cost["total_cost_cents"] == 358


def test_operation_bulletin_matches_header(factory: Cli) -> None:
    bulletin = factory.ok("style bulletin", key="ST-100")
    assert bulletin["operations"] == 2
    assert bulletin["bulletin_smv"] == "12.5000"
    assert bulletin["header_smv"] == "12.5"
    assert bulletin["drift_minutes"] == "0.0000"
    assert bulletin["by_machine"] == {"flatlock": "10.0000", "overlock": "2.5000"}


def test_operation_bulletin_drift_is_reported(factory: Cli) -> None:
    factory.ok(
        "operation create",
        style_id="ST-100",
        seq=3,
        name="Attach label",
        machine="single_needle",
        smv_minutes="0.75",
    )
    bulletin = factory.ok("style bulletin", key="ST-100")
    assert bulletin["bulletin_smv"] == "13.2500"
    assert bulletin["drift_minutes"] == "0.7500"
    assert bulletin["by_machine"]["single_needle"] == "0.7500"


def test_tna_generation_backwards_and_idempotent(factory: Cli) -> None:
    generated = factory.ok("purchase-order tna-generate", key="PO-1")
    assert generated["created"] == 12
    assert generated["existing"] == 0
    assert generated["ship_date"] == "2026-04-01"
    names = [row["name"] for row in generated["rows"]]
    assert names[0] == "order_confirmation"
    assert names[-1] == "shipment"
    planned = {row["name"]: row["planned_date"] for row in generated["rows"]}
    assert planned["shipment"] == "2026-04-01"
    # Final audit three business days before Wednesday 2026-04-01.
    assert planned["final_audit"] == "2026-03-27"
    again = factory.ok("purchase-order tna-generate", key="PO-1")
    assert again["created"] == 0
    assert again["existing"] == 12
    assert factory.ok("tna-task list", limit=50)["total"] == 12


def test_tna_status_overdue_and_verdict(factory: Cli) -> None:
    factory.ok("purchase-order tna-generate", key="PO-1")
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-01-05")
    assert status["tasks"] == 12
    assert status["done"] == 0
    assert status["verdict"] in {"on_track", "at_risk"}
    late_code, late, _ = factory.run("purchase-order tna-status", key="PO-1", as_of="2026-04-02")
    assert late_code == 1
    assert late["verdict"] == "late"
    assert late["overdue"] == 12
    assert late["days_to_ship"] == -1
    first = late["rows"][0]
    assert first["days_overdue"] > first["business_days_overdue"]


def test_tna_task_completion_reduces_overdue(factory: Cli) -> None:
    generated = factory.ok("purchase-order tna-generate", key="PO-1")
    for row in generated["rows"]:
        factory.ok("tna-task transition", key=str(row["id"]), to="done")
    status = factory.ok("purchase-order tna-status", key="PO-1", as_of="2026-04-02")
    assert status["done"] == 12
    assert status["overdue"] == 0
    assert status["verdict"] == "on_track"


def test_late_risk_windows(factory: Cli) -> None:
    far = factory.ok("purchase-order late-risk", as_of="2026-01-05")
    assert far["at_risk"] == 0
    near = factory.ok("purchase-order late-risk", as_of="2026-03-25")
    assert near["at_risk"] == 1
    row = near["rows"][0]
    assert row["po"] == "PO-1"
    assert row["days_to_ship"] == 7
    assert row["verdict"] == "due_soon"
    assert row["matrix_balanced"] is True
    assert row["remaining"] == 1000
    overdue = factory.ok("purchase-order late-risk", as_of="2026-04-03")
    assert overdue["rows"][0]["verdict"] == "overdue"
    assert overdue["rows"][0]["days_to_ship"] == -2


def test_bundle_moves_one_stage_at_a_time(factory: Cli) -> None:
    bundle = make_bundle(factory)
    assert bundle["stage"] == "cut"
    skip = factory.refused("bundle move", key="BND-1", to_stage="finishing")
    assert skip["error"] == "stage_skip"
    assert skip["details"]["from"] == "cut"
    assert skip["details"]["to"] == "finishing"
    for stage in ("sewing", "finishing", "packing"):
        moved = factory.ok("bundle move", key="BND-1", to_stage=stage)
        assert moved["stage"] == stage
        assert moved["status"] == "open"
    shipped = factory.ok("bundle move", key="BND-1", to_stage="shipped")
    assert shipped["stage"] == "shipped"
    assert shipped["status"] == "shipped"
    refused = factory.refused("bundle move", key="BND-1", to_stage="shipped")
    assert refused["error"] == "bad_transition"


def test_wip_by_stage(factory: Cli) -> None:
    make_bundle(factory, "BND-1", 50)
    factory.ok(
        "bundle create", code="BND-2", cut_plan_id="CP-1", colour="navy", size="L", quantity=30
    )
    factory.ok("bundle move", key="BND-2", to_stage="sewing")
    wip = factory.ok("bundle wip")
    by_stage = {row["stage"]: row for row in wip["rows"]}
    assert by_stage["cut"] == {"stage": "cut", "bundles": 1, "pieces": 50}
    assert by_stage["sewing"]["pieces"] == 30
    assert by_stage["packing"]["pieces"] == 0
    assert wip["total_pieces"] == 80


def seed_production(factory: Cli) -> None:
    entries = [(8, 120, 3), (9, 150, 2), (10, 150, 1), (11, 80, 4)]
    for hour, produced, defects in entries:
        factory.ok(
            "production-entry create",
            line_id="L-1",
            po_id="PO-1",
            entry_date="2026-03-02",
            hour=hour,
            produced=produced,
            defects=defects,
            operators_present=25,
        )


def test_line_efficiency_and_dhu_exact(factory: Cli) -> None:
    seed_production(factory)
    result = factory.ok("sewing-line efficiency", key="L-1", as_of="2026-03-02")
    assert result["produced"] == 500
    assert result["defects"] == 10
    assert result["dhu"] == "2.00"
    # Earned 500 x 12.5 SMV = 6250; attended 25 x 480 = 12000.
    assert result["earned_minutes"] == "6250.00"
    assert result["attended_minutes"] == "12000"
    assert result["efficiency_pct"] == "52.08"
    assert result["rows"][0]["po_code"] == "PO-1"


def test_line_efficiency_empty_day_is_zero_not_error(factory: Cli) -> None:
    result = factory.ok("sewing-line efficiency", key="L-1", as_of="2026-03-03")
    assert result["produced"] == 0
    assert result["dhu"] == "0"
    assert result["efficiency_pct"] == "0"
    assert result["rows"] == []


def test_hourly_profile_peak(factory: Cli) -> None:
    seed_production(factory)
    profile = factory.ok("sewing-line hourly", key="L-1", as_of="2026-03-02")
    assert [row["hour"] for row in profile["rows"]] == [8, 9, 10, 11]
    assert profile["peak_produced"] == 150
    assert profile["peak_hour"] in {9, 10}
    empty = factory.ok("sewing-line hourly", key="L-1", as_of="2026-03-04")
    assert empty["peak_hour"] is None
    assert empty["rows"] == []


def test_cut_reconciliation_counts(factory: Cli) -> None:
    make_bundle(factory, "BND-1", 600)
    factory.ok(
        "bundle create", code="BND-2", cut_plan_id="CP-1", colour="navy", size="L", quantity=380
    )
    factory.ok(
        "carton create",
        code="CTN-1",
        po_id="PO-1",
        colour="navy",
        size_mix="S:M:L 1:2:1",
        quantity=500,
        gross_weight_kg="42.5",
    )
    result = factory.ok("purchase-order reconciliation", key="PO-1")
    assert result["ordered"] == 1000
    assert result["planned"] == 1000
    assert result["bundled"] == 980
    assert result["packed"] == 500
    assert result["shipped"] == 0
    assert result["cut_variance"] == -20
    assert result["ship_shortage"] == 1000


def test_line_operator_skill_records(factory: Cli) -> None:
    operator = factory.ok(
        "line-operator create",
        line_id="L-1",
        operator_code="OP-01",
        name="Mona",
        skill_grade="A",
        efficiency_bp=9200,
    )
    assert operator["status"] == "active"
    assert operator["efficiency_bp"] == 9200
    factory.ok("line-operator transition", key=str(operator["id"]), to="absent")
    listed = factory.ok("line-operator list", status="absent")
    assert listed["total"] == 1
    assert listed["rows"][0]["operator_code"] == "OP-01"
