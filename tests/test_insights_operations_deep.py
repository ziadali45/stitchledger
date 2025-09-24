"""Operations-deep insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, report

OPERATIONS_DEEP_NAMES = [
    "ops-buyer-open-value",
    "ops-style-open-quantity",
    "ops-line-operators-gap",
    "ops-machine-kind-age",
    "ops-maintenance-cost-kind",
    "ops-meter-kind-cost",
    "ops-roll-status-length",
    "ops-roll-colour-length",
    "ops-reservation-status-metres",
    "ops-bundle-stage-quantity",
    "ops-cutplan-efficiency-band",
    "ops-finishing-process-defects",
    "ops-carton-status-weight",
    "ops-shipment-method-quantity",
    "ops-booking-carrier-open",
    "ops-invoice-status-balance",
    "ops-debit-status-balance",
    "ops-penalty-status-amount",
    "ops-subcontract-vendor-open",
    "ops-sample-kind-decision",
    "ops-inspection-kind-result",
    "ops-audit-category-severity",
    "ops-certificate-kind-expiry",
    "ops-trim-status-value",
    "ops-tna-owner-open",
]


def test_operations_deep_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, OPERATIONS_DEEP_NAMES)


def test_buyer_open_value(factory: Cli) -> None:
    result = report(factory, "ops-buyer-open-value")
    (row,) = result["rows"]
    assert row["buyer"] == "B-01"
    assert row["orders"] == 1
    assert row["open_value_cents"] == 625_000


def test_style_open_quantity(factory: Cli) -> None:
    result = report(factory, "ops-style-open-quantity")
    (row,) = result["rows"]
    assert row["category"] == "knit_top"
    assert row["open_quantity"] == 1000


def test_roll_status_length(factory: Cli) -> None:
    result = report(factory, "ops-roll-status-length")
    assert result["rows"]
    total_rolls = sum(row["rolls"] for row in result["rows"])
    assert total_rolls >= 1
