"""Penalty accrual outcomes: exact cents, idempotence, debit notes."""

from __future__ import annotations

from tests.conftest import Cli, refused_call

from stitchledger.engine import run_calc

# PO-1: 1000 x 625c = 625000c order value, 100bp/week = 6250c per week,
# default cap 1000bp = 62500c. Ship date 2026-04-01.


def accrue(cli: Cli, as_of: str = "2026-04-20") -> dict:
    return cli.ok("penalty accrue", as_of=as_of)


def test_accrual_run_creates_each_late_week_once(factory: Cli) -> None:
    accrual_run_result = accrue(factory)
    assert accrual_run_result["created_count"] == 3  # 19 days late -> weeks 1..3
    assert accrual_run_result["created_cents"] == 18750
    assert [row["code"] for row in accrual_run_result["created"]] == [
        "PEN-PO-1-W1",
        "PEN-PO-1-W2",
        "PEN-PO-1-W3",
    ]
    again = accrue(factory)
    assert again["created_count"] == 0
    assert again["verdict"] == "nothing_due"
    later = accrue(factory, "2026-04-27")
    assert later["created_count"] == 1
    assert later["created"][0]["week_no"] == 4


def test_accrual_before_ship_date_nothing_due(factory: Cli) -> None:
    accrual_before_result = accrue(factory, "2026-03-31")
    assert accrual_before_result["created_count"] == 0


def test_manual_accrual_exact_amount_and_guards(factory: Cli) -> None:
    record = factory.penalty_accrual("PEN-M1", week_no=1, days_late=5, accrued_date="2026-04-06")
    assert record["amount_cents"] == 6250
    assert record["cumulative_cents"] == 6250
    duplicate = factory.refused_create(
        "penalty-accrual", code="PEN-M2", week_no=1, days_late=6, accrued_date="2026-04-07"
    )
    assert duplicate["error"] == "accrual_exists"
    mismatch = factory.refused_create(
        "penalty-accrual", code="PEN-M3", week_no=3, days_late=5, accrued_date="2026-04-06"
    )
    assert mismatch["error"] == "week_mismatch"
    assert mismatch["details"]["expected_week"] == 1
    not_late = factory.refused_create(
        "penalty-accrual", code="PEN-M4", week_no=1, days_late=0, accrued_date="2026-04-01"
    )
    assert not_late["error"] == "not_late"


def test_accrual_without_penalty_clause_refused(factory: Cli) -> None:
    factory.purchase_order("PO-2", quantity="100", order_date="2026-01-06", ship_date="2026-04-02")
    accrual_without_refused = factory.refused_create(
        "penalty-accrual", "PEN-X", po_id="PO-2", week_no=1, days_late=3, accrued_date="2026-04-05"
    )
    assert accrual_without_refused["error"] == "no_penalty_clause"


def test_cap_setting_bounds_incremental_weeks(factory: Cli) -> None:
    factory.ok("settings set", key="penalty_cap_bp", value="150")
    week1 = factory.penalty_accrual("PEN-C1", week_no=1, days_late=7, accrued_date="2026-04-08")
    assert week1["amount_cents"] == 6250
    week2 = factory.penalty_accrual("PEN-C2", week_no=2, days_late=14, accrued_date="2026-04-15")
    # Cap is 1.5% of 625000 = 9375 cumulative; week 2 adds only 3125.
    assert week2["amount_cents"] == 3125
    assert week2["cumulative_cents"] == 9375


def test_generic_paths_cannot_waive_or_reprice(factory: Cli) -> None:
    accrue(factory, "2026-04-08")
    factory.unusable("penalty-accrual", "transition", "--key", "PEN-PO-1-W1", "--to", "waived")
    factory.unusable("penalty-accrual", "update", "--key", "PEN-PO-1-W1", "--amount-cents", "1.00")
    shown = factory.ok("penalty-accrual show", key="PEN-PO-1-W1")
    assert shown["amount_cents"] == 6250
    assert shown["status"] == "accrued"


def test_waive_needs_approver_and_reason(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.create("actor", "merch", name="Merch", role="merchandiser")
    waive_needs_payload = factory.negative(
        "penalty-accrual",
        "waive",
        "--key",
        "PEN-PO-1-W1",
        "--reason",
        "buyer agreed",
        actor="merch",
    )
    assert waive_needs_payload["error"] == "permission_denied"
    waived = factory.ok("penalty-accrual waive", key="PEN-PO-1-W1", reason="buyer agreed extension")
    assert waived["status"] == "waived"
    assert waived["waiver_reason"] == "buyer agreed extension"
    again = factory.refused("penalty-accrual waive", key="PEN-PO-1-W1", reason="again")
    assert again["error"] == "bad_transition"


def test_debit_note_lifecycle_settles_accruals(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.ok("penalty-accrual waive", key="PEN-PO-1-W1", reason="extension agreed")
    note = factory.debit_note()
    assert note["amount_cents"] == 6250  # only week 2 remained accrued
    assert note["accruals_invoiced"] == 1
    accrual = factory.ok("penalty-accrual show", key="PEN-PO-1-W2")
    assert accrual["status"] == "invoiced"
    early = factory.refused("debit-note settle", key="DN-1", amount="62.50")
    assert early["error"] == "bad_transition"
    factory.ok("debit-note transition", key="DN-1", to="accepted")
    over = factory.refused("debit-note settle", key="DN-1", amount="62.51")
    assert over["error"] == "overpayment"
    assert over["details"]["outstanding_cents"] == 6250
    part = factory.ok("debit-note settle", key="DN-1", amount="25.00")
    assert part["verdict"] == "part_paid"
    assert part["outstanding_cents"] == 3750
    done = factory.ok("debit-note settle", key="DN-1", amount="37.50")
    assert done["status"] == "settled"
    accrual = factory.ok("penalty-accrual show", key="PEN-PO-1-W2")
    assert accrual["status"] == "settled"


def test_debit_note_without_accruals_refused(factory: Cli) -> None:
    factory.refused_create("debit-note", code="DN-1", error="nothing_accrued")


def test_exposure_projection(factory: Cli) -> None:
    exposure_projection_code, exposure_projection_payload, _ = factory.run(
        "penalty", "exposure", "--as-of", "2026-03-20"
    )
    assert exposure_projection_code == 0
    assert exposure_projection_payload["verdict"] == "clear"
    accrue(factory, "2026-04-15")
    exposure_projection_payload = factory.negative("penalty", "exposure", "--as-of", "2026-04-15")
    exposure_projection_row = exposure_projection_payload["rows"][0]
    assert exposure_projection_row["weeks_accrued"] == 2
    assert exposure_projection_row["accrued_cents"] == 12500
    assert exposure_projection_row["next_week_cents"] == 6250
    assert exposure_projection_row["cap_cents"] == 62500
    assert exposure_projection_payload["total_open_by_currency"] == {"USD": 12500}
    assert exposure_projection_row["open_amount"] == "125.00"
    assert exposure_projection_row["currency"] == "USD"


def test_penalty_reports(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.debit_note()
    by_buyer = factory.ok("report run", name="penalty-exposure-by-buyer", as_of="2026-04-16")
    assert by_buyer["rows"][0]["buyer"] == "B-01"
    assert by_buyer["rows"][0]["invoiced_cents"] == 12500
    by_status = factory.ok("report run", name="accruals-by-status", as_of="2026-04-16")
    assert by_status["rows"] == [
        {"status": "invoiced", "accruals": 2, "amount_cents": 12500, "latest_week": 2}
    ]
    open_notes = factory.ok("report run", name="debit-notes-open", as_of="2026-04-16")
    assert open_notes["rows"][0]["outstanding_cents"] == 12500


def test_penalty_calculators() -> None:
    headroom = run_calc(
        "penalty-cap-headroom",
        {
            "order_value_cents": 625000,
            "penalty_bp_per_week": 100,
            "cap_bp": 1000,
            "accrued_cents": 50000,
        },
    )
    assert headroom["weekly_penalty_cents"] == 6250
    assert headroom["headroom_cents"] == 12500
    assert headroom["weeks_to_cap"] == 2
    early = run_calc(
        "early-ship-discount",
        {
            "order_value_cents": 625000,
            "discount_bp": 50,
            "days_early": 10,
            "holding_cents_per_day": 400,
        },
    )
    assert early["discount_cents"] == 3125
    assert early["holding_saved_cents"] == 4000
    assert early["verdict"] == "ship_early"
    settlement = run_calc(
        "debit-note-settlement", {"note_cents": 12500, "invoice_cents": 10000, "deduct_bp": 10000}
    )
    assert settlement["deduction_cents"] == 10000
    assert settlement["cash_cents"] == 2500
    assert settlement["invoice_after_cents"] == 0
    projection = run_calc(
        "late-week-projection",
        {"order_value_cents": 625000, "penalty_bp_per_week": 100, "cap_bp": 250, "weeks": 4},
    )
    assert projection["schedule_cents"] == [6250, 12500, 15625, 15625]
    assert projection["cap_week"] == 3
    refused_call(
        run_calc,
        "late-week-projection",
        {"order_value_cents": 625000, "penalty_bp_per_week": 100, "weeks": 60},
    )


def test_settle_scopes_to_the_notes_own_accruals(factory: Cli) -> None:
    accrue(factory, "2026-04-15")  # weeks 1-2
    first = factory.debit_note()
    assert first["amount_cents"] == 12500
    accrue(factory, "2026-04-29")  # weeks 3-4 accrue after DN-1 issued
    second = factory.debit_note("DN-2", issued_date="2026-04-30")
    assert second["amount_cents"] == 12500
    factory.ok("debit-note transition", key="DN-1", to="accepted")
    factory.ok("debit-note transition", key="DN-2", to="accepted")
    done = factory.ok("debit-note settle", key="DN-1", amount="125.00")
    assert done["accruals_settled"] == 2
    statuses = {
        code: factory.ok("penalty-accrual show", key=code)["status"]
        for code in ("PEN-PO-1-W1", "PEN-PO-1-W2", "PEN-PO-1-W3", "PEN-PO-1-W4")
    }
    assert statuses == {
        "PEN-PO-1-W1": "settled",
        "PEN-PO-1-W2": "settled",
        "PEN-PO-1-W3": "invoiced",
        "PEN-PO-1-W4": "invoiced",
    }
    audit = factory.ok("audit list", entity="penalty_accruals", limit=50)
    settled_rows = [row for row in audit["rows"] if row["action"] == "penalty-accrual.settle"]
    assert len(settled_rows) == 2  # one audit row per settled accrual
    assert all("debit-note id=" in row["detail"] for row in settled_rows)
    done2 = factory.ok("debit-note settle", key="DN-2", amount="125.00")
    assert done2["accruals_settled"] == 2
    assert factory.ok("penalty-accrual show", key="PEN-PO-1-W4")["status"] == "settled"
