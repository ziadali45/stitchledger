"""Seventh insight-report batch: round-3 service rows."""

from __future__ import annotations

from tests.conftest import Cli, report

NEW_REPORTS = [
    "amendments-by-kind",
    "bookings-by-status",
    "fit-comments-by-area",
    "machines-by-kind",
    "maintenance-cost-by-kind",
    "energy-by-month",
    "subcontract-by-process",
    "incentives-by-period",
    "wash-by-result",
    "labels-by-status",
    "samples-by-decision",
    "certifications-by-level",
    "amendments-open",
    "maintenance-overdue",
    "quotes-by-method",
]


def test_new_reports_run_and_list(factory: Cli) -> None:
    listing = factory.ok("report list")
    assert listing["total"] == 113
    names = {row["name"] for row in listing["rows"]}
    assert set(NEW_REPORTS) <= names
    for name in NEW_REPORTS:
        assert isinstance(report(factory, name)["rows"], list)


def test_seeded_service_reports(factory: Cli) -> None:
    factory.ok(
        "order-amendment create", code="AMD-1", po_id="PO-1", kind="quantity", new_quantity=1100
    )
    rows = report(factory, "amendments-by-kind")["rows"]
    assert rows == [{"kind": "quantity", "status": "proposed", "amendments": 1}]
    factory.ok(
        "machine create",
        code="M-1",
        name="Sewing machine 1",
        kind="sewing",
        line_id="L-1",
        installed_date="2026-01-01",
    )
    rows = report(factory, "machines-by-kind")["rows"]
    assert rows == [{"kind": "sewing", "line": "L-1", "machines": 1}]
    factory.ok(
        "maintenance-job create",
        code="JOB-1",
        machine_id="M-1",
        kind="breakdown",
        scheduled_date="2026-03-01",
    )
    factory.ok(
        "maintenance-job complete",
        key="JOB-1",
        completed_date="2026-03-01",
        downtime_minutes=90,
        cost="25.00",
    )
    rows = report(factory, "maintenance-cost-by-kind")["rows"]
    assert rows[0]["kind"] == "breakdown"
    assert rows[0]["downtime_minutes"] == 90
    assert rows[0]["cost_cents"] == 2500
    factory.ok(
        "utility-meter create",
        code="ELEC-1",
        name="Main electricity",
        kind="electricity",
        unit="kWh",
        rate_cents_per_unit="0.12",
    )
    factory.ok(
        "meter-reading create",
        code="RD-1",
        meter_id="ELEC-1",
        reading_date="2026-02-28",
        value="10000",
    )
    factory.ok(
        "meter-reading create",
        code="RD-2",
        meter_id="ELEC-1",
        reading_date="2026-03-31",
        value="15000",
    )
    rows = report(factory, "energy-by-month")["rows"]
    march = next(row for row in rows if row["month"] == "2026-03")
    assert march["consumption"] == 5000.0
    assert march["cost_cents"] == 60000
    factory.ok(
        "operator-certification create",
        code="CERT-1",
        operator_code="OP-1",
        skill="sewing",
        level="advanced",
        issued_date="2025-04-01",
        expiry_date="2026-04-01",
    )
    rows = report(factory, "certifications-by-level")["rows"]
    assert rows[0]["level"] == "advanced"
    assert rows[0]["expiring_soon"] == 1
    assert rows[0]["expired"] == 0


def test_open_amendment_and_overdue_reports(factory: Cli) -> None:
    factory.ok(
        "order-amendment create", code="AMD-9", po_id="PO-1", kind="price", new_price_cents="6.50"
    )
    rows = report(factory, "amendments-open")["rows"]
    assert rows[0]["code"] == "AMD-9"
    assert rows[0]["new_price_cents"] == 650
    factory.ok(
        "machine create", code="M-9", name="Press", kind="pressing", installed_date="2026-01-01"
    )
    factory.ok(
        "maintenance-job create",
        code="JOB-9",
        machine_id="M-9",
        kind="inspection",
        scheduled_date="2026-03-01",
    )
    rows = report(factory, "maintenance-overdue")["rows"]
    assert rows[0]["code"] == "JOB-9"
    assert rows[0]["days_overdue"] == 19
