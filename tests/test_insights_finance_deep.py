"""Finance-deep insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, report

FINANCE_DEEP_NAMES = [
    "order-value-by-status-month",
    "buyer-price-band",
    "cost-actual-by-category",
    "cost-actual-by-order",
    "debit-note-position",
    "penalty-waiver-position",
    "buyer-overdue-invoices",
    "lc-milestone-value-by-order",
    "freight-cost-exposure",
    "subcontract-spend-by-vendor",
    "incentive-cost-by-scheme",
    "maintenance-kind-cost",
    "energy-cost-by-month",
    "trim-inventory-value-by-unit",
    "fabric-stock-value-by-colour",
    "reservation-metres-by-order",
    "shipment-value-by-method",
    "container-booking-mix",
    "amendment-value-impact",
    "sample-cost-rounds",
    "style-bom-unit-cost",
    "operation-smv-by-style",
    "carton-weight-by-order",
    "production-output-value",
    "buyer-payment-terms",
]


def test_finance_deep_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, FINANCE_DEEP_NAMES)


def test_buyer_price_band(factory: Cli) -> None:
    result = report(factory, "buyer-price-band")
    (row,) = result["rows"]
    assert row["buyer"] == "B-01"
    assert row["avg_price_cents"] == 625


def test_buyer_payment_terms(factory: Cli) -> None:
    factory.invoice("INV-F", amount_cents="80.00", issued_date="2026-03-01", due_date="2026-04-01")
    result = report(factory, "buyer-payment-terms")
    (row,) = result["rows"]
    assert row["open_invoices"] == 1
    assert row["outstanding_cents"] == 8000


def test_operation_smv_by_style(factory: Cli) -> None:
    result = report(factory, "operation-smv-by-style")
    (row,) = result["rows"]
    assert row["style"] == "ST-100"
    assert row["operations"] >= 1
