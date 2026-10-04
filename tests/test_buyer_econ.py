"""Buyer risk board, payment profile and credit headroom outcomes.

Seeded arithmetic: PO-1 is 1000 pieces at 625 cents = 625000 cents
open value shipping 2026-04-01 for buyer B-01, the only buyer, so
concentration is the full 15 points until a second buyer appears.
"""

from __future__ import annotations

from tests.conftest import Cli


def risk_row(factory: Cli, as_of: str, buyer: str = "B-01") -> dict:
    risk_row_code, risk_row_payload, _ = factory.run("finance buyer-risk-board", as_of=as_of)
    assert risk_row_code in (0, 1) and isinstance(risk_row_payload, dict)
    return next(row for row in risk_row_payload["rows"] if row["buyer"] == buyer)


def issue_debit_note(factory: Cli) -> None:
    """Accrue two late weeks (6250 cents each) and invoice them.

    PO-1 ships 2026-04-01 at 100bp per week on 625000 cents, so
    accruing at 2026-04-15 creates weeks 1-2 totalling 12500; the
    debit note amount is that sum, then 31.25 is settled (25%).
    """
    factory.ok("penalty accrue", as_of="2026-04-15")
    factory.debit_note()
    factory.ok("debit-note transition", key="DN-1", to="accepted")
    factory.ok("debit-note settle", key="DN-1", amount="31.25")


def test_risk_board_seeded_buyer_is_low(factory: Cli) -> None:
    risk_board_payload = factory.ok("finance buyer-risk-board", as_of="2026-03-30")
    assert risk_board_payload["verdict"] == "calm"
    assert risk_board_payload["buyers"] == 1
    assert risk_board_payload["factory_open_value_cents_by_currency"] == {"USD": 625000}
    assert risk_board_payload["by_band"] == {"low": 1, "watch": 0, "high": 0, "critical": 0}
    (risk_board_row,) = risk_board_payload["rows"]
    assert risk_board_row["risk_score"] == "15.0"
    assert risk_board_row["band"] == "low"
    assert risk_board_row["concentration_points"] == "15.0"
    assert risk_board_row["overdue_points"] == "0.0"
    assert risk_board_row["unpaid_points"] == "0.0"
    assert risk_board_row["findings_points"] == "0.0"
    assert risk_board_row["late_points"] == "0.0"
    assert risk_board_row["open_value_cents"] == 625000


def test_risk_board_unpaid_invoice_raises_watch(factory: Cli, invoice_made: Cli) -> None:
    # Invoiced 625000, paid 0, not yet due and order not late on
    # 2026-03-30: unpaid share is the full 20 points; score 20 + 15.
    risk_board_payload = factory.negative("finance buyer-risk-board", as_of="2026-03-30")
    assert risk_board_payload["verdict"] == "watch_present"
    (risk_board_row,) = risk_board_payload["rows"]
    assert risk_board_row["unpaid_points"] == "20.0"
    assert risk_board_row["overdue_points"] == "0.0"
    assert risk_board_row["risk_score"] == "35.0"
    assert risk_board_row["band"] == "watch"
    assert risk_board_row["outstanding_cents"] == 625000


def test_risk_board_overdue_and_late_is_critical(factory: Cli, invoice_made: Cli) -> None:
    # By 2026-06-01 the invoice (due 2026-05-20) is fully overdue
    # (30), unpaid (20), the open order is late (15) and B-01 is
    # the whole factory book (15): 80.0, critical.
    risk_board_payload = factory.negative("finance buyer-risk-board", as_of="2026-06-01")
    assert risk_board_payload["verdict"] == "critical_present"
    (risk_board_row,) = risk_board_payload["rows"]
    assert risk_board_row["overdue_points"] == "30.0"
    assert risk_board_row["late_points"] == "15.0"
    assert risk_board_row["risk_score"] == "80.0"
    assert risk_board_row["band"] == "critical"
    assert risk_board_row["overdue_cents"] == 625000


def test_risk_board_findings_points_capped(factory: Cli) -> None:
    for risk_board_code, severity in (
        ("FND-1", "critical"),
        ("FND-2", "critical"),
        ("FND-3", "major"),
    ):
        factory.audit_finding(
            risk_board_code, severity=severity, description="open finding", due_date="2026-05-01"
        )
    risk_board_row = risk_row(factory, "2026-03-30")
    # 10 + 10 + 4 = 24, capped at the 20-point component ceiling.
    assert risk_board_row["findings_points"] == "20.0"
    assert risk_board_row["risk_score"] == "35.0"


def test_risk_board_concentration_splits_across_buyers(factory: Cli) -> None:
    factory.buyer("B-02", name="Southwind", country="FR")
    factory.purchase_order("PO-2", buyer_id="B-02", quantity=500)
    risk_board_payload = factory.ok("finance buyer-risk-board", as_of="2026-03-30")
    # Open book 625000 + 312500 = 937500; shares 2/3 and 1/3 of the
    # 15 concentration points.
    assert risk_board_payload["factory_open_value_cents_by_currency"] == {"USD": 937500}
    assert [row["buyer"] for row in risk_board_payload["rows"]] == ["B-01", "B-02"]
    assert risk_board_payload["rows"][0]["concentration_points"] == "10.0"
    assert risk_board_payload["rows"][0]["risk_score"] == "10.0"
    assert risk_board_payload["rows"][1]["concentration_points"] == "5.0"
    assert risk_board_payload["rows"][1]["risk_score"] == "5.0"


def test_payment_profile_ageing_buckets(factory: Cli, invoice_made: Cli) -> None:
    # INV-1 already invoices PO-1 in full; further invoices need
    # their own orders under the cumulative invoice cap.
    factory.purchase_order("PO-2", quantity=500)
    factory.invoice(
        "INV-2",
        po_id="PO-2",
        amount_cents="1000.00",
        issued_date="2026-02-01",
        due_date="2026-03-01",
    )
    factory.ok("invoice pay", key="INV-2", amount="400.00")
    factory.purchase_order("PO-3", quantity=500)
    factory.invoice(
        "INV-3",
        po_id="PO-3",
        amount_cents="500.00",
        issued_date="2025-11-01",
        due_date="2025-12-01",
    )
    payment_profile_payload = factory.negative(
        "buyer payment-profile", key="B-01", as_of="2026-04-10"
    )
    assert payment_profile_payload["verdict"] == "severe_overdue"
    assert payment_profile_payload["invoices"] == 3
    assert payment_profile_payload["invoiced_cents"] == 775000
    assert payment_profile_payload["paid_cents"] == 40000
    assert payment_profile_payload["outstanding_cents"] == 735000
    assert payment_profile_payload["paid_ratio_pct"] == "5.16"
    # INV-2 balance 60000 is 40 days overdue; INV-3 50000 is 130.
    assert payment_profile_payload["ageing_cents"] == {
        "current": 625000,
        "1_30": 0,
        "31_60": 60000,
        "61_90": 0,
        "over_90": 50000,
    }
    # (60000*40 + 50000*130) / 735000 = 12.1 weighted days.
    assert payment_profile_payload["weighted_days_overdue"] == "12.1"
    assert payment_profile_payload["oldest_overdue_invoice"] == "INV-3"
    assert payment_profile_payload["payment_terms_days"] == 30


def test_payment_profile_debit_note_recovery(factory: Cli) -> None:
    issue_debit_note(factory)
    payment_profile_payload = factory.ok("buyer payment-profile", key="B-01", as_of="2026-04-20")
    assert payment_profile_payload["verdict"] == "settled"
    assert payment_profile_payload["debit_notes_issued_cents"] == 12500
    assert payment_profile_payload["debit_notes_recovered_cents"] == 3125
    assert payment_profile_payload["debit_notes_open_cents"] == 9375
    assert payment_profile_payload["debit_recovery_pct"] == "25.00"
    # Accruals moved to invoiced when the note was issued.
    assert payment_profile_payload["penalty_open_cents"] == 12500
    assert payment_profile_payload["penalty_waived_cents"] == 0
    assert payment_profile_payload["paid_ratio_pct"] is None
    assert payment_profile_payload["weighted_days_overdue"] == "0.0"


def test_payment_profile_current_only(factory: Cli, invoice_made: Cli) -> None:
    payment_profile_payload = factory.ok("buyer payment-profile", key="B-01", as_of="2026-04-10")
    assert payment_profile_payload["verdict"] == "current"
    assert payment_profile_payload["ageing_cents"]["current"] == 625000
    assert payment_profile_payload["oldest_overdue_invoice"] is None


def headroom(factory: Cli, limit: int, proposed: int = 0) -> dict:
    return factory.ok(
        "buyer credit-headroom",
        key="B-01",
        as_of="2026-03-30",
        credit_limit_cents=limit,
        proposed_order_cents=proposed,
    )


def test_credit_headroom_comfortable(factory: Cli) -> None:
    credit_headroom_payload = headroom(factory, 1000000, proposed=300000)
    assert credit_headroom_payload["exposure_cents"] == 625000
    assert credit_headroom_payload["open_orders_cents"] == 625000
    assert credit_headroom_payload["outstanding_invoices_cents"] == 0
    assert credit_headroom_payload["utilisation_pct"] == "62.50"
    assert credit_headroom_payload["headroom_cents"] == 375000
    assert credit_headroom_payload["proposed_fits"] is True
    assert credit_headroom_payload["verdict"] == "comfortable"
    assert credit_headroom_payload["exposure_amount"] == "6250.00"


def test_credit_headroom_proposed_exceeds(factory: Cli) -> None:
    credit_headroom_payload = factory.negative(
        "buyer credit-headroom",
        key="B-01",
        as_of="2026-03-30",
        credit_limit_cents=1000000,
        proposed_order_cents=400000,
    )
    assert credit_headroom_payload["verdict"] == "proposed_exceeds"
    assert credit_headroom_payload["proposed_fits"] is False
    assert credit_headroom_payload["headroom_cents"] == 375000


def test_credit_headroom_tight_and_over_limit(factory: Cli) -> None:
    tight = headroom(factory, 700000)
    assert tight["utilisation_pct"] == "89.29"
    assert tight["verdict"] == "tight"
    over = factory.negative(
        "buyer credit-headroom", key="B-01", as_of="2026-03-30", credit_limit_cents=600000
    )
    assert over["verdict"] == "over_limit"
    assert over["headroom_cents"] == -25000
    assert over["utilisation_pct"] == "104.17"


def test_credit_headroom_counts_invoices_and_debit_notes(factory: Cli, invoice_made: Cli) -> None:
    issue_debit_note(factory)
    credit_headroom_payload = headroom(factory, 2000000)
    # 625000 open orders + 625000 invoices + 9375 debit balance.
    assert credit_headroom_payload["exposure_cents"] == 1259375
    assert credit_headroom_payload["outstanding_invoices_cents"] == 625000
    assert credit_headroom_payload["open_debit_notes_cents"] == 9375
    assert credit_headroom_payload["utilisation_pct"] == "62.97"


def test_credit_headroom_zero_limit_unusable(factory: Cli) -> None:
    credit_headroom_payload = factory.unusable(
        "buyer credit-headroom", key="B-01", as_of="2026-03-30", credit_limit_cents=0
    )
    assert isinstance(credit_headroom_payload, dict)
    assert credit_headroom_payload["error"] == "out_of_range"


def test_buyer_economics_reports(factory: Cli, invoice_made: Cli) -> None:
    issue_debit_note(factory)
    book = factory.ok("report run", name="buyer-exposure-book", as_of="2026-04-20")
    (buyer_economics_row,) = book["rows"]
    assert buyer_economics_row["buyer"] == "B-01"
    assert buyer_economics_row["open_orders_cents"] == 625000
    assert buyer_economics_row["outstanding_cents"] == 625000
    ageing = factory.ok("report run", name="invoice-ageing-by-buyer", as_of="2026-06-01")
    (aged,) = ageing["rows"]
    # INV-1 due 2026-05-20 is 12 days overdue on 2026-06-01.
    assert aged["current_cents"] == 0
    assert aged["overdue_1_30_cents"] == 625000
    assert aged["overdue_31_60_cents"] == 0
    assert aged["overdue_over_60_cents"] == 0
    penalties = factory.ok("report run", name="penalty-accruals-by-buyer", as_of="2026-04-20")
    (accrual,) = penalties["rows"]
    assert accrual["buyer"] == "B-01"
    assert accrual["status"] == "invoiced"
    assert accrual["accruals"] == 2
    assert accrual["amount_cents"] == 12500
