"""Quality-deep insight reports: exact seeded outcomes."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, report

QUALITY_DEEP_NAMES = [
    "inspection-pass-by-buyer",
    "inspection-pass-by-style",
    "inspector-workload-outcomes",
    "defect-severity-by-style",
    "defect-code-frequency",
    "rework-ageing-by-status",
    "rework-closure-rate",
    "fabric-test-verdicts",
    "fabric-test-open-ageing",
    "roll-inspection-points",
    "audit-finding-severity",
    "capa-closure-by-owner",
    "fit-comment-severity",
    "sample-decision-turnaround",
    "certificate-expiry-horizon",
    "chemical-restriction-coverage",
    "grade-rule-coverage",
    "operator-certification-levels",
    "line-operator-skill-mix",
    "finishing-defect-rate-by-order",
    "wash-shrinkage-target-gap",
    "barcode-status-mix",
    "label-serial-ranges",
    "trim-stock-status-value",
    "remnant-ageing-by-colour",
]


def test_quality_deep_reports_listed_and_run(factory: Cli) -> None:
    assert_reports(factory, QUALITY_DEEP_NAMES)


def test_inspection_pass_by_buyer(factory: Cli) -> None:
    factory.inspection("INS-Q", kind="final", lot_size=1000, aql="2.5")
    result = report(factory, "inspection-pass-by-buyer")
    (row,) = result["rows"]
    assert row["buyer"] == "B-01"
    assert row["inspections"] == 1


def test_trim_stock_status_value(factory: Cli) -> None:
    factory.create(
        "trim-stock",
        "TRM-Q",
        item_code="ZIP-1",
        description="Zips",
        quantity=100,
        unit="piece",
        unit_cost_cents="0.10",
    )
    result = report(factory, "trim-stock-status-value")
    (row,) = result["rows"]
    assert row["value_cents"] == 1000


def test_label_serial_ranges(factory: Cli) -> None:
    factory.label_batch("LB-Q", kind="carton", prefix="CTN", start_serial=101, label_count=50)
    result = report(factory, "label-serial-ranges")
    (row,) = result["rows"]
    assert row["first_serial"] == 101
    assert row["last_serial"] == 150


def test_audit_finding_severity(factory: Cli) -> None:
    factory.audit_finding("FND-Q", category="safety", description="Guard", due_date="2026-04-01")
    result = report(factory, "audit-finding-severity")
    (row,) = result["rows"]
    assert row["category"] == "safety"
    assert row["findings"] == 1
