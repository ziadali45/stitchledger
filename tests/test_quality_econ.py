"""Cost-of-quality outcomes: priced failure, weighted defects, audit score."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, close, make_bundle, open_final, produce


def seed_quality(cli: Cli) -> None:
    make_bundle(cli)
    cli.create(
        "rework-order", code="RW-1", defect_code="OPEN_SEAM", quantity=20, opened_date="2026-03-18"
    )
    cli.create(
        "rework-order", code="RW-2", defect_code="HOLE", quantity=5, opened_date="2026-03-18"
    )
    cli.ok("rework-order transition", key="RW-2", to="scrapped")
    cli.create("inspection", code="INS-IN", kind="inline", lot_size=100, aql="2.5")
    close(cli, "INS-IN", 2, date="2026-03-19")
    accept_final(cli)
    produce(cli, 1000, defects=10)


def test_cost_of_quality_prices_each_failure(factory: Cli) -> None:
    seed_quality(factory)
    cost_of_result = factory.ok(
        "quality cost",
        as_of="2026-03-31",
        rework_cents_per_piece=50,
        scrap_cents_per_piece=400,
        inspection_cents_per_lot=2000,
    )
    assert cost_of_result["rework_cents"] == 1000
    assert cost_of_result["scrap_cents"] == 2000
    assert cost_of_result["inspection_lots"] == 2
    assert cost_of_result["inspection_cents"] == 4000
    assert cost_of_result["total_cents"] == 7000
    assert cost_of_result["per_produced_piece_cents"] == "7.00"
    assert cost_of_result["share_of_revenue_pct"] == "1.12"
    assert cost_of_result["largest_part"] == "inspection_cents"
    assert cost_of_result["verdict"] == "within_budget"


def test_cost_of_quality_over_budget_with_penalty(factory: Cli) -> None:
    seed_quality(factory)
    factory.ok("penalty accrue", as_of="2026-04-27")
    cost_of_result = factory.negative(
        "quality",
        "cost",
        "--as-of",
        "2026-04-27",
        "--rework-cents-per-piece",
        "500",
        "--scrap-cents-per-piece",
        "4000",
        "--inspection-cents-per-lot",
        "20000",
    )
    assert cost_of_result["penalty_cents"] == 25000
    assert cost_of_result["verdict"] == "over_budget"


def test_defect_cost_severity_weighted(factory: Cli) -> None:
    open_final(factory, "INS-F")
    factory.create(
        "defect-record", defect_code="OPEN_SEAM", category="stitching", count=2, severity="critical"
    )
    factory.create(
        "defect-record", defect_code="SHADE", category="fabric", count=10, severity="minor"
    )
    defect_cost_result = factory.ok("quality defect-cost", cost_cents_per_defect=100)
    assert defect_cost_result["total_cents"] == 2000
    by_category = {row["category"]: row for row in defect_cost_result["rows"]}
    assert by_category["stitching"]["weighted"] == 10
    assert by_category["stitching"]["cost_cents"] == 1000
    assert by_category["fabric"]["share_pct"] == "50.00"


def test_defect_cost_empty(factory: Cli) -> None:
    defect_cost_result = factory.negative(
        "quality", "defect-cost", "--cost-cents-per-defect", "100"
    )
    assert defect_cost_result["verdict"] == "no_defects"
    assert defect_cost_result["top_category"] is None


def test_audit_readiness_components(factory: Cli) -> None:
    audit_readiness_result = factory.negative("purchase-order", "audit-readiness", "--key", "PO-1")
    assert audit_readiness_result["score"] == 30  # no final, no inline; comments+rework clear
    assert audit_readiness_result["verdict"] == "not_ready"
    seed_quality(factory)
    audit_readiness_result = factory.ok("purchase-order audit-readiness", key="PO-1")
    assert audit_readiness_result["components"] == {
        "final_audit": 40,
        "inline_pass_rate": 30,
        "critical_comments": 15,
        "rework_queue": 0,
    }
    assert audit_readiness_result["score"] == 85
    assert audit_readiness_result["verdict"] == "ready"
    assert audit_readiness_result["rework_open_pieces"] == 20


def test_audit_readiness_critical_comment_costs_points(factory: Cli) -> None:
    seed_quality(factory)
    factory.ok(
        "sample create",
        code="SMP-FIT",
        style_id="ST-100",
        kind="fit",
        sent_date="2026-02-01",
        due_date="2026-02-08",
    )
    factory.create(
        "fit-comment", code="FC-1", area="neckline", comment="collar waves", severity="critical"
    )
    audit_readiness_result = factory.negative("purchase-order", "audit-readiness", "--key", "PO-1")
    assert audit_readiness_result["critical_open"] == 1
    assert audit_readiness_result["score"] == 70
    assert audit_readiness_result["verdict"] == "at_risk"
