"""Second round-6 insight family runs on the seeded factory exactly."""

from __future__ import annotations

from tests.conftest import Cli, assert_reports, produce

ROUND6_MORE_REPORTS = [
    "penalty-days-late-by-buyer",
    "debit-note-recovery-rate",
    "sample-round-cycle-by-kind",
    "fit-comment-verification-backlog",
    "incentive-efficiency-band-payout",
    "amendment-impact-by-kind",
    "subcontract-received-yield-by-vendor",
    "certification-expiry-horizon",
    "reservation-held-by-fabric-colour",
    "label-serial-span-by-order",
    "barcode-retired-share-by-style",
    "wash-batch-weight-yield",
    "machine-kind-age-profile",
    "maintenance-kind-downtime-share",
    "meter-consumption-cost-by-kind",
    "grade-rule-measurement-coverage",
    "remnant-metres-by-colour-status",
    "finishing-rework-share-by-process",
    "capa-verification-lag-by-owner",
    "cost-actual-per-piece-by-order",
    "bundle-short-rework-by-size",
    "production-operator-hour-productivity",
    "certificate-issuer-coverage",
    "audit-finding-due-horizon",
]


def report(factory: Cli, name: str, as_of: str = "2026-03-20") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def test_every_round6_more_report_runs_on_seeded_factory(factory: Cli) -> None:
    assert_reports(factory, ROUND6_MORE_REPORTS)


def test_cost_actual_per_piece_exact_cents(factory: Cli) -> None:
    factory.cost_actual(category="fabric", amount_cents="4500.00", recorded_date="2026-03-10")
    factory.cost_actual(category="labour", amount_cents="1500.00", recorded_date="2026-03-11")
    payload = report(factory, "cost-actual-per-piece-by-order")
    row = next(item for item in payload["rows"] if item["po"] == "PO-1")
    # Seeded PO-1 is 1000 pieces: 600000 actual cents is 600.00 a piece.
    assert row["quantity"] == 1000
    assert row["cost_lines"] == 2
    assert row["actual_cents"] == 600000
    assert row["cents_per_piece"] == "600.00"


def test_operator_hour_productivity_from_production_entry(factory: Cli) -> None:
    produce(factory, 500, entry_date="2026-03-19")
    payload = report(factory, "production-operator-hour-productivity")
    row = next(item for item in payload["rows"] if item["line"] == "L-1")
    assert row["produced"] == 500
    assert row["operator_hours"] > 0
    assert row["pieces_per_operator_hour"] is not None


def test_debit_note_recovery_outstanding(factory: Cli) -> None:
    # Penalty accrual at 2026-04-15 books two late weeks on PO-1;
    # the debit note carries that 12500-cent sum, 31.25 settled.
    factory.ok("penalty accrue", as_of="2026-04-15")
    factory.debit_note(code="DN-1")
    factory.ok("debit-note transition", key="DN-1", to="accepted")
    factory.ok("debit-note settle", key="DN-1", amount="31.25")
    payload = report(factory, "debit-note-recovery-rate")
    row = next(item for item in payload["rows"] if item["amount_cents"] == 12500)
    assert row["notes"] == 1
    assert row["paid_cents"] == 3125
    assert row["outstanding_cents"] == 9375


def test_audit_finding_due_horizon_overdue(factory: Cli) -> None:
    factory.audit_finding(
        code="AF-1",
        category="safety",
        severity="critical",
        description="Blocked exit",
        due_date="2026-03-01",
    )
    payload = report(factory, "audit-finding-due-horizon", as_of="2026-03-20")
    row = next(item for item in payload["rows"] if item["severity"] == "critical")
    assert row["open_findings"] == 1
    assert row["overdue"] == 1
    assert row["earliest_due"] == "2026-03-01"
