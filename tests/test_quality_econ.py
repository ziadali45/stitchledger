"""Cost-of-quality outcomes: priced failure, weighted defects, audit score."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, close, make_bundle, open_final, produce


def seed_quality(cli: Cli) -> None:
    make_bundle(cli)
    cli.ok(
        "rework-order create",
        code="RW-1",
        bundle_id="BND-1",
        defect_code="OPEN_SEAM",
        quantity=20,
        opened_date="2026-03-18",
    )
    cli.ok(
        "rework-order create",
        code="RW-2",
        bundle_id="BND-1",
        defect_code="HOLE",
        quantity=5,
        opened_date="2026-03-18",
    )
    cli.ok("rework-order transition", key="RW-2", to="scrapped")
    cli.ok("inspection create", code="INS-IN", po_id="PO-1", kind="inline", lot_size=100, aql="2.5")
    close(cli, "INS-IN", 2, date="2026-03-19")
    accept_final(cli)
    produce(cli, 1000, defects=10)


def test_cost_of_quality_prices_each_failure(factory: Cli) -> None:
    seed_quality(factory)
    result = factory.ok(
        "quality cost",
        as_of="2026-03-31",
        rework_cents_per_piece=50,
        scrap_cents_per_piece=400,
        inspection_cents_per_lot=2000,
    )
    assert result["rework_cents"] == 1000
    assert result["scrap_cents"] == 2000
    assert result["inspection_lots"] == 2
    assert result["inspection_cents"] == 4000
    assert result["total_cents"] == 7000
    assert result["per_produced_piece_cents"] == "7.00"
    assert result["share_of_revenue_pct"] == "1.12"
    assert result["largest_part"] == "inspection_cents"
    assert result["verdict"] == "within_budget"


def test_cost_of_quality_over_budget_with_penalty(factory: Cli) -> None:
    seed_quality(factory)
    factory.ok("penalty accrue", as_of="2026-04-27")
    code, result, _ = factory.run(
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
    assert code == 1
    assert result["penalty_cents"] == 25000
    assert result["verdict"] == "over_budget"


def test_defect_cost_severity_weighted(factory: Cli) -> None:
    open_final(factory, "INS-F")
    factory.ok(
        "defect-record create",
        inspection_id="INS-F",
        defect_code="OPEN_SEAM",
        category="stitching",
        count=2,
        severity="critical",
    )
    factory.ok(
        "defect-record create",
        inspection_id="INS-F",
        defect_code="SHADE",
        category="fabric",
        count=10,
        severity="minor",
    )
    result = factory.ok("quality defect-cost", cost_cents_per_defect=100)
    assert result["total_cents"] == 2000
    by_category = {row["category"]: row for row in result["rows"]}
    assert by_category["stitching"]["weighted"] == 10
    assert by_category["stitching"]["cost_cents"] == 1000
    assert by_category["fabric"]["share_pct"] == "50.00"


def test_defect_cost_empty(factory: Cli) -> None:
    code, result, _ = factory.run("quality", "defect-cost", "--cost-cents-per-defect", "100")
    assert code == 1
    assert result["verdict"] == "no_defects"
    assert result["top_category"] is None


def test_audit_readiness_components(factory: Cli) -> None:
    code, result, _ = factory.run("purchase-order", "audit-readiness", "--key", "PO-1")
    assert code == 1
    assert result["score"] == 30  # no final, no inline; comments+rework clear
    assert result["verdict"] == "not_ready"
    seed_quality(factory)
    result = factory.ok("purchase-order audit-readiness", key="PO-1")
    assert result["components"] == {
        "final_audit": 40,
        "inline_pass_rate": 30,
        "critical_comments": 15,
        "rework_queue": 0,
    }
    assert result["score"] == 85
    assert result["verdict"] == "ready"
    assert result["rework_open_pieces"] == 20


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
    factory.ok(
        "fit-comment create",
        code="FC-1",
        sample_id="SMP-FIT",
        area="neckline",
        comment="collar waves",
        severity="critical",
    )
    code, result, _ = factory.run("purchase-order", "audit-readiness", "--key", "PO-1")
    assert code == 1
    assert result["critical_open"] == 1
    assert result["score"] == 70
    assert result["verdict"] == "at_risk"
