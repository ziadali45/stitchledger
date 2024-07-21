"""Sixth insight-report batch: round-3 operational rows."""

from __future__ import annotations

from tests.conftest import Cli, report

NEW_REPORTS = [
    "sample-decision-times",
    "fit-comments-by-severity",
    "bookings-by-method",
    "wash-quantity-by-process",
    "penalty-by-month",
    "debit-notes-by-buyer",
    "incentives-by-scheme",
    "quotes-expiring-soon",
    "labels-by-prefix",
    "operators-by-grade",
    "absence-by-line",
    "barcode-by-style",
]


def test_new_reports_run_and_list(factory: Cli) -> None:
    listing = factory.ok("report list")
    assert listing["total"] == 110
    names = {row["name"] for row in listing["rows"]}
    assert set(NEW_REPORTS) <= names
    for name in NEW_REPORTS:
        assert isinstance(report(factory, name)["rows"], list)


def test_penalty_and_quote_reports(factory: Cli) -> None:
    factory.ok("penalty accrue", as_of="2026-04-20")
    rows = report(factory, "penalty-by-month")["rows"]
    assert rows == [{"month": "2026-04", "accruals": 3, "amount_cents": 18750, "open_cents": 18750}]
    factory.ok(
        "freight-quote create",
        code="Q-1",
        carrier="Oceanic",
        method="sea",
        origin="Port A",
        destination="Port B",
        rate_cents_per_cbm=5000,
        transit_days=20,
        valid_until="2026-04-01",
    )
    rows = report(factory, "quotes-expiring-soon")["rows"]
    assert len(rows) == 1
    assert rows[0]["code"] == "Q-1"
    assert rows[0]["days_left"] == 12


def test_label_operator_absence_reports(factory: Cli) -> None:
    factory.ok(
        "label-batch create",
        code="LB-1",
        po_id="PO-1",
        kind="carton",
        prefix="CTN",
        start_serial=1,
        label_count=100,
    )
    rows = report(factory, "labels-by-prefix")["rows"]
    assert rows == [
        {"prefix": "CTN", "batches": 1, "labels": 100, "first_serial": 1, "last_serial": 100}
    ]
    factory.ok(
        "line-operator create",
        line_id="L-1",
        operator_code="OP-1",
        name="Operator One",
        skill_grade="A",
        efficiency_bp=9000,
    )
    rows = report(factory, "operators-by-grade")["rows"]
    assert rows[0]["skill_grade"] == "A"
    assert rows[0]["avg_efficiency_bp"] == 11000.0
    factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date="2026-03-20",
        hour=9,
        produced=800,
        defects=0,
        operators_present=20,
    )
    rows = report(factory, "absence-by-line")["rows"]
    assert rows[0]["roster"] == 25
    assert rows[0]["avg_present"] == 20.0
    assert rows[0]["produced"] == 800


def test_sample_and_booking_reports(factory: Cli) -> None:
    factory.ok(
        "sample create",
        code="SMP-1",
        style_id="ST-100",
        kind="proto",
        sent_date="2026-01-10",
        due_date="2026-01-20",
    )
    factory.ok(
        "sample decide",
        key="SMP-1",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-01-17",
    )
    rows = report(factory, "sample-decision-times")["rows"]
    assert rows == [{"kind": "proto", "decided": 1, "avg_days": 7.0, "slowest_days": 7}]
    factory.ok(
        "shipment-booking create",
        code="BK-1",
        po_id="PO-1",
        carrier="Oceanic",
        method="sea",
        etd="2026-03-30",
        eta="2026-04-25",
        cutoff_date="2026-03-28",
        container_type="40hq",
    )
    rows = report(factory, "bookings-by-method")["rows"]
    assert rows == [{"method": "sea", "bookings": 1, "transit_days": 26}]
