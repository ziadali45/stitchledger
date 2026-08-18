"""Round-7 insight report outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli

REPORT_NAMES = (
    "invoice-due-month-outstanding",
    "inspection-defect-rate-by-kind",
    "rework-repeat-bundles-by-defect",
    "carton-density-by-colour",
    "shipment-quantity-by-method-status",
    "bundle-open-age-by-stage",
    "cut-plan-planned-share-of-order",
    "operator-grade-mix-by-line",
    "style-category-sold-value",
    "fabric-roll-gsm-spread-by-fabric",
    "trim-zero-stock-items",
    "sample-overdue-days-by-kind",
    "production-hour-band-output",
    "defect-count-by-inspector",
    "maintenance-interval-by-kind",
    "meter-reading-span-by-meter",
    "wash-batch-weight-by-recipe",
    "label-serial-span-by-kind-status",
    "remnant-stock-by-fabric-status",
    "reservation-held-age-by-order",
    "certificate-matrix-by-kind-issuer",
    "audit-finding-age-by-buyer-severity",
    "capa-closure-rate-by-owner",
    "fit-comment-backlog-by-round",
    "po-colour-mix-open",
    "production-defect-rate-by-hour",
    "bundle-quantity-band-by-stage",
    "carton-size-mix-frequency",
    "invoice-terms-band-by-buyer",
    "style-smv-band-open-orders",
    "fabric-width-band-stock",
    "trim-unit-cost-band-stock",
    "sample-decision-share-by-kind",
    "certificate-expiry-year",
    "maintenance-cost-share-by-machine",
    "meter-reading-count-by-kind",
    "order-ageing-by-buyer",
    "production-by-line-month",
    "defect-share-by-severity-month",
    "carton-status-ageing",
    "invoice-paid-share-by-buyer",
    "style-target-cost-gap",
    "roll-points-band-stock",
    "trim-cover-status-mix",
    "sample-ageing-by-kind-status",
    "certificate-issuer-horizon",
    "machine-age-band-downtime",
    "meter-consumption-share-by-kind",
    "buyer-order-velocity-by-month",
    "line-defect-velocity-by-week",
    "inspection-velocity-by-kind-month",
    "carton-value-density-by-colour",
    "invoice-velocity-by-month",
    "style-velocity-by-category-month",
    "roll-receipt-velocity-by-month",
    "trim-stock-velocity-by-unit",
    "sample-velocity-by-kind-month",
    "certificate-velocity-by-kind-year",
    "machine-job-velocity-by-kind-month",
    "meter-cost-velocity-by-kind-month",
    "buyer-value-share",
    "defect-code-concentration",
    "inspection-result-share",
    "carton-size-concentration",
    "invoice-status-concentration",
    "style-order-concentration",
    "roll-supplier-concentration",
    "trim-value-concentration",
    "sample-decision-share",
    "certificate-kind-concentration",
    "machine-kind-concentration",
    "meter-kind-concentration",
    "largest-open-orders",
    "worst-defect-inspections",
    "slowest-sample-decisions",
    "heaviest-cartons",
    "largest-outstanding-invoices",
    "highest-value-styles",
    "longest-available-rolls",
    "dearest-trim-stock",
    "soonest-expiring-certificates",
    "longest-downtime-jobs",
    "largest-meter-readings",
    "latest-shipments",
    "buyer-style-matrix",
    "line-style-output",
    "inspection-order-defects",
    "carton-shipment-cover",
    "invoice-shipment-lag",
    "style-fabric-usage",
    "roll-order-allocation",
    "trim-demand-by-unit-status",
    "sample-order-lag",
    "certificate-buyer-cover",
    "machine-line-downtime",
    "meter-reading-extremes-by-kind",
    "order-status-pipeline",
    "production-line-status-mix",
    "inspection-kind-result-flow",
    "carton-status-flow",
    "invoice-status-flow",
    "style-category-status-mix",
    "roll-status-flow",
    "trim-status-flow",
    "sample-status-flow",
    "certificate-kind-status-mix",
    "machine-status-flow",
    "maintenance-status-flow",
    "orders-by-ship-week",
    "production-by-weekday",
    "inspections-by-weekday",
    "cartons-by-creation-month",
    "invoices-by-due-month",
    "orders-by-season-month",
    "rolls-by-receipt-week",
    "trims-by-creation-month",
    "samples-by-due-month",
    "certificates-by-expiry-year",
    "maintenance-by-scheduled-week",
    "meter-readings-by-weekday",
    "average-order-size-by-buyer",
    "average-production-by-line",
    "average-defects-by-kind",
    "average-carton-weight-by-colour",
    "average-invoice-by-buyer",
    "average-price-by-category",
    "average-roll-length-by-supplier",
    "average-trim-cost-by-unit",
    "average-sample-rounds-by-kind",
    "average-certificate-life-by-kind",
    "average-downtime-by-machine-kind",
    "average-meter-cost-by-kind",
    "order-quantity-bands",
    "production-hour-bands",
    "defect-count-bands",
    "carton-quantity-bands",
    "invoice-value-bands",
    "price-bands-by-category",
    "roll-length-bands",
    "trim-quantity-bands",
    "sample-round-bands",
    "certificate-life-bands",
    "downtime-bands",
    "meter-cost-bands",
)


def _report(factory: Cli, name: str) -> dict:
    return factory.ok("report run", name=name, as_of="2026-04-10")


def test_round7_reports_run(factory: Cli) -> None:
    for name in REPORT_NAMES:
        result = _report(factory, name)
        assert result["report"] == name
        assert result["total"] == len(result["rows"])


def test_invoice_due_month_outstanding(factory: Cli) -> None:
    factory.invoice(amount_cents="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="400.00")
    (row,) = _report(factory, "invoice-due-month-outstanding")["rows"]
    assert row["due_month"] == "2026-05"
    assert row["outstanding_cents"] == 60000


def test_style_category_sold_value(factory: Cli) -> None:
    (row,) = _report(factory, "style-category-sold-value")["rows"]
    assert row["pieces"] == 1000
    assert row["value_cents"] == 625000


