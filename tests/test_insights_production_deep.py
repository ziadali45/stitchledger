"""Production-deep insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, only_row, report

PRODUCTION_DEEP_NAMES = [
    "line-output-by-week",
    "line-defect-rate",
    "bundle-stage-ageing",
    "cutplan-marker-efficiency",
    "finishing-throughput-by-process",
    "carton-fill-by-order",
    "shipment-on-time-by-buyer",
    "buyer-lead-time-profile",
    "buyer-order-mix",
    "style-order-value-rank",
    "invoice-collection-by-buyer",
    "penalty-exposure-by-order",
    "lc-milestone-position",
    "booking-cutoff-pressure",
    "freight-quote-spread",
    "wash-outcome-by-recipe",
    "label-issue-by-kind",
    "maintenance-downtime-by-machine",
    "energy-cost-by-meter",
    "inspection-result-mix",
    "defect-category-pareto",
    "rework-open-by-defect",
    "sample-round-outcomes",
    "subcontract-vendor-position",
    "incentive-payout-by-line",
]


def test_production_deep_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, PRODUCTION_DEEP_NAMES)


def test_line_defect_rate_exact(factory: Cli) -> None:
    factory.production_entry(produced=400, defects=8)
    factory.production_entry(hour=10, produced=600, defects=12)
    result = report(factory, "line-defect-rate")
    only_row(result, line="L-1", produced=1000, defect_rate_bp=200)


def test_buyer_order_mix_value(factory: Cli) -> None:
    result = report(factory, "buyer-order-mix")
    only_row(result, buyer="B-01", orders=1, pieces=1000, value_cents=625000)


def test_order_lead_time_exact(factory: Cli) -> None:
    result = report(factory, "buyer-lead-time-profile")
    (row,) = result["rows"]
    assert row["buyer"] == "B-01"
    assert row["avg_lead_days"] == "86.00"
    assert row["shortest_days"] == 86


def test_invoice_collection_outstanding(factory: Cli) -> None:
    factory.invoice(
        "INV-DEEP", amount_cents="200.00", issued_date="2026-03-01", due_date="2026-04-01"
    )
    result = report(factory, "invoice-collection-by-buyer")
    only_row(result, invoiced_cents=20000, outstanding_cents=20000)


def test_cutplan_marker_efficiency(factory: Cli) -> None:
    factory.cut_plan(
        "CP-DEEP", marker_length_m="6.5", plies=100, efficiency_bp=8500, planned_qty=650
    )
    result = report(factory, "cutplan-marker-efficiency")
    only_row(result, po="PO-1", worst_efficiency_bp=8500, planned_qty=650)


def test_bundle_stage_ageing(factory: Cli) -> None:
    factory.cut_plan(
        "CP-AGE", marker_length_m="6.5", plies=100, efficiency_bp=8500, planned_qty=650
    )
    factory.bundle("BND-AGE", cut_plan_id="CP-AGE", quantity=50)
    result = report(factory, "bundle-stage-ageing")
    stages = {row["stage"]: row for row in result["rows"]}
    assert stages["cut"]["pieces"] == 50


def test_style_order_value_rank(factory: Cli) -> None:
    result = report(factory, "style-order-value-rank")
    only_row(result, style="ST-100", pieces=1000)
