"""Pipeline and data-quality insight reports: exact seeded outcomes."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import Cli, assert_reports, report
from tests.test_pipeline_dq import legacy_row

PIPELINE_REPORT_NAMES = [
    "pipeline-assertion-history",
    "pipeline-latest-violations",
    "pipeline-run-actors",
    "bundle-import-refusal-rate",
    "bundle-import-recent",
    "orders-without-matrix-lines",
    "styles-without-bom",
    "styles-without-operations",
    "buyers-without-orders",
    "lines-without-operators",
    "machines-without-maintenance",
    "meters-without-readings",
    "findings-without-capa",
    "samples-without-comments",
    "cartons-unshipped-age",
    "invoices-unpaid-age-buckets",
    "certificates-by-kind-status",
    "operator-cert-expiring",
    "subcontract-open-age",
    "wash-batches-open",
    "label-batches-void-share",
    "barcode-coverage-by-style",
    "trim-low-stock-value",
    "freight-quotes-stale-active",
    "amendments-pending-age",
]


def test_pipeline_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, PIPELINE_REPORT_NAMES)


def test_assertion_history_counts_pass_and_fail(factory: Cli) -> None:
    factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    factory.po_line(colour="black", size="XL", quantity=400)
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    result = report(factory, "pipeline-assertion-history")
    (row,) = result["rows"]
    assert row["kind"] == "dq_matrix"
    assert row["runs"] == 2
    assert row["passes"] == 1
    assert row["fails"] == 1
    assert row["worst_violations"] == 1


def test_latest_violations_states_actor(factory: Cli) -> None:
    factory.ok("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    result = report(factory, "pipeline-latest-violations")
    (row,) = result["rows"]
    assert row["kind"] == "dq_cartons"
    assert row["violations"] == 0
    assert row["assertion"] == "pass"
    assert row["actor"] == "amina"


def test_bundle_import_refusal_rate_report(factory: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "rates.json"
    factory.ok("bundle export", path=str(bundle_path))
    factory.negative("bundle import", path=str(bundle_path))
    result = report(factory, "bundle-import-refusal-rate")
    (row,) = result["rows"]
    assert row["actor"] == "amina"
    assert row["imports"] == 1
    assert row["applied"] == 0
    assert row["refusal_rate_bp"] == 10000


def test_orders_without_matrix_lines(factory: Cli) -> None:
    factory.purchase_order("PO-NOMATRIX", quantity=250)
    result = report(factory, "orders-without-matrix-lines")
    codes = [row["po"] for row in result["rows"]]
    assert codes == ["PO-NOMATRIX"]
    assert result["rows"][0]["quantity"] == 250


def test_styles_without_bom_and_operations(factory: Cli) -> None:
    factory.style("ST-BARE", name="Bare style", category="dress", smv_minutes="15")
    bom = report(factory, "styles-without-bom")
    assert [row["style"] for row in bom["rows"]] == ["ST-BARE"]
    operations = report(factory, "styles-without-operations")
    assert [row["style"] for row in operations["rows"]] == ["ST-BARE"]


def test_buyers_and_lines_gaps(factory: Cli) -> None:
    factory.buyer("B-IDLE", name="Idle Buyer", country="FR")
    buyers = report(factory, "buyers-without-orders")
    assert [row["buyer"] for row in buyers["rows"]] == ["B-IDLE"]
    lines = report(factory, "lines-without-operators")
    assert [row["line"] for row in lines["rows"]] == ["L-1"]
    assert lines["rows"][0]["planned_operators"] == 25


def test_machines_and_meters_gaps(factory: Cli) -> None:
    factory.machine("M-DQ", name="Overlock 2", kind="overlock", installed_date="2026-01-15")
    machines = report(factory, "machines-without-maintenance")
    assert [row["machine"] for row in machines["rows"]] == ["M-DQ"]
    factory.utility_meter("GAS-1", name="Gas", kind="gas", unit="m3", rate_cents_per_unit="0.30")
    meters = report(factory, "meters-without-readings")
    assert [row["meter"] for row in meters["rows"]] == ["GAS-1"]


def test_findings_without_capa(factory: Cli) -> None:
    factory.audit_finding(
        "FND-GAP", category="safety", description="Guard missing", due_date="2026-04-01"
    )
    result = report(factory, "findings-without-capa")
    assert [row["finding"] for row in result["rows"]] == ["FND-GAP"]
    assert result["rows"][0]["severity"] == "major"


def test_invoices_unpaid_age_buckets(factory: Cli) -> None:
    factory.invoice(
        "INV-OLD", amount_cents="100.00", issued_date="2026-01-01", due_date="2026-01-15"
    )
    factory.invoice(
        "INV-NEW", amount_cents="50.00", issued_date="2026-03-01", due_date="2026-04-15"
    )
    result = report(factory, "invoices-unpaid-age-buckets", as_of="2026-03-20")
    buckets = {row["age_bucket"]: row for row in result["rows"]}
    assert buckets["over_60"]["outstanding_cents"] == 10000
    assert buckets["current"]["outstanding_cents"] == 5000


def test_freight_quotes_expired_active(factory: Cli) -> None:
    factory.freight_quote(
        "FQ-OLD",
        carrier="Oceanic",
        method="sea",
        origin="Port A",
        destination="Port B",
        rate_cents_per_cbm="40.00",
        transit_days=30,
        valid_until="2026-02-01",
    )
    result = report(factory, "freight-quotes-stale-active", as_of="2026-03-20")
    (row,) = result["rows"]
    assert row["code"] == "FQ-OLD"
    assert row["days_expired"] == 47


def test_trim_low_stock_value(factory: Cli) -> None:
    factory.create(
        "trim-stock",
        "TRM-LOW",
        item_code="BTN-9",
        description="Buttons",
        quantity=200,
        unit="piece",
        unit_cost_cents="0.05",
    )
    factory.ok("trim-stock transition", key="TRM-LOW", to="low")
    result = report(factory, "trim-low-stock-value")
    (row,) = result["rows"]
    assert row["item_code"] == "BTN-9"
    assert row["value_cents"] == 1000


def test_amendments_pending_age(factory: Cli) -> None:
    factory.order_amendment("AMD-GAP", kind="quantity", new_quantity=1100)
    legacy_row(
        factory,
        "UPDATE order_amendments SET created_at = '2026-03-01T00:00:00' WHERE code = 'AMD-GAP'",
    )
    result = report(factory, "amendments-pending-age", as_of="2026-03-20")
    (row,) = result["rows"]
    assert row["amendment"] == "AMD-GAP"
    assert row["age_days"] == 19
