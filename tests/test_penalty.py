"""Penalty accrual outcomes: exact cents, idempotence, debit notes."""

from __future__ import annotations

import pytest
from tests.conftest import Cli

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError

# PO-1: 1000 x 625c = 625000c order value, 100bp/week = 6250c per week,
# default cap 1000bp = 62500c. Ship date 2026-04-01.


def accrue(cli: Cli, as_of: str = "2026-04-20") -> dict:
    return cli.ok("penalty accrue", as_of=as_of)


def test_accrual_run_creates_each_late_week_once(factory: Cli) -> None:
    result = accrue(factory)
    assert result["created_count"] == 3  # 19 days late -> weeks 1..3
    assert result["created_cents"] == 18750
    assert [row["code"] for row in result["created"]] == [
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
    result = accrue(factory, "2026-03-31")
    assert result["created_count"] == 0


def test_manual_accrual_exact_amount_and_guards(factory: Cli) -> None:
    record = factory.ok(
        "penalty-accrual create",
        code="PEN-M1",
        po_id="PO-1",
        week_no=1,
        days_late=5,
        accrued_date="2026-04-06",
    )
    assert record["amount_cents"] == 6250
    assert record["cumulative_cents"] == 6250
    duplicate = factory.refused(
        "penalty-accrual create",
        code="PEN-M2",
        po_id="PO-1",
        week_no=1,
        days_late=6,
        accrued_date="2026-04-07",
    )
    assert duplicate["error"] == "accrual_exists"
    mismatch = factory.refused(
        "penalty-accrual create",
        code="PEN-M3",
        po_id="PO-1",
        week_no=3,
        days_late=5,
        accrued_date="2026-04-06",
    )
    assert mismatch["error"] == "week_mismatch"
    assert mismatch["details"]["expected_week"] == 1
    not_late = factory.refused(
        "penalty-accrual create",
        code="PEN-M4",
        po_id="PO-1",
        week_no=1,
        days_late=0,
        accrued_date="2026-04-01",
    )
    assert not_late["error"] == "not_late"


def test_accrual_without_penalty_clause_refused(factory: Cli) -> None:
    factory.ok(
        "purchase-order create",
        code="PO-2",
        buyer_id="B-01",
        style_id="ST-100",
        quantity="100",
        unit_price_cents="6.25",
        order_date="2026-01-06",
        ship_date="2026-04-02",
    )
    refused = factory.refused(
        "penalty-accrual create",
        code="PEN-X",
        po_id="PO-2",
        week_no=1,
        days_late=3,
        accrued_date="2026-04-05",
    )
    assert refused["error"] == "no_penalty_clause"


def test_cap_setting_bounds_incremental_weeks(factory: Cli) -> None:
    factory.ok("settings set", key="penalty_cap_bp", value="150")
    week1 = factory.ok(
        "penalty-accrual create",
        code="PEN-C1",
        po_id="PO-1",
        week_no=1,
        days_late=7,
        accrued_date="2026-04-08",
    )
    assert week1["amount_cents"] == 6250
    week2 = factory.ok(
        "penalty-accrual create",
        code="PEN-C2",
        po_id="PO-1",
        week_no=2,
        days_late=14,
        accrued_date="2026-04-15",
    )
    # Cap is 1.5% of 625000 = 9375 cumulative; week 2 adds only 3125.
    assert week2["amount_cents"] == 3125
    assert week2["cumulative_cents"] == 9375


def test_generic_paths_cannot_waive_or_reprice(factory: Cli) -> None:
    accrue(factory, "2026-04-08")
    code, _, _ = factory.run(
        "penalty-accrual", "transition", "--key", "PEN-PO-1-W1", "--to", "waived"
    )
    assert code == 2
    code, _, _ = factory.run(
        "penalty-accrual", "update", "--key", "PEN-PO-1-W1", "--amount-cents", "1.00"
    )
    assert code == 2
    shown = factory.ok("penalty-accrual show", key="PEN-PO-1-W1")
    assert shown["amount_cents"] == 6250
    assert shown["status"] == "accrued"


def test_waive_needs_approver_and_reason(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.ok("actor create", code="merch", name="Merch", role="merchandiser")
    code, payload, _ = factory.run(
        "penalty-accrual",
        "waive",
        "--key",
        "PEN-PO-1-W1",
        "--reason",
        "buyer agreed",
        actor="merch",
    )
    assert code == 1
    assert payload["error"] == "permission_denied"
    waived = factory.ok("penalty-accrual waive", key="PEN-PO-1-W1", reason="buyer agreed extension")
    assert waived["status"] == "waived"
    assert waived["waiver_reason"] == "buyer agreed extension"
    again = factory.refused("penalty-accrual waive", key="PEN-PO-1-W1", reason="again")
    assert again["error"] == "bad_transition"


def test_debit_note_lifecycle_settles_accruals(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.ok("penalty-accrual waive", key="PEN-PO-1-W1", reason="extension agreed")
    note = factory.ok("debit-note create", code="DN-1", po_id="PO-1", issued_date="2026-04-16")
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
    refused = factory.refused(
        "debit-note create", code="DN-1", po_id="PO-1", issued_date="2026-04-16"
    )
    assert refused["error"] == "nothing_accrued"


def test_exposure_projection(factory: Cli) -> None:
    code, payload, _ = factory.run("penalty", "exposure", "--as-of", "2026-03-20")
    assert code == 0
    assert payload["verdict"] == "clear"
    accrue(factory, "2026-04-15")
    code, payload, _ = factory.run("penalty", "exposure", "--as-of", "2026-04-15")
    assert code == 1
    row = payload["rows"][0]
    assert row["weeks_accrued"] == 2
    assert row["accrued_cents"] == 12500
    assert row["next_week_cents"] == 6250
    assert row["cap_cents"] == 62500
    assert payload["total_open_usd"] == "125.00"


def test_penalty_reports(factory: Cli) -> None:
    accrue(factory, "2026-04-15")
    factory.ok("debit-note create", code="DN-1", po_id="PO-1", issued_date="2026-04-16")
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
    with pytest.raises(StitchError):
        run_calc(
            "late-week-projection",
            {"order_value_cents": 625000, "penalty_bp_per_week": 100, "weeks": 60},
        )
