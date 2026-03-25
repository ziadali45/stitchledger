"""Finance data-quality assertions: seeded pass, legacy rows fail.

Each assertion guards a commercial invariant generic update and
domain commands now enforce; rows that arrived without those
guards are seeded directly and must still be caught.
"""

from __future__ import annotations

import sqlite3

import pytest
from tests.conftest import Cli, make_invoice


def _legacy(factory: Cli, sql: str, params: tuple[object, ...] = ()) -> None:
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute(sql, params)


def _seed_finance(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.lc_milestone("LC-DQ", name="Deposit", pct_bp=3000, due_date="2026-02-01")
    factory.freight_quote("FQ-DQ", rate_cents_per_cbm="10.00", transit_days=20,
                          valid_until="2026-12-31")
    factory.cost_actual(amount_cents="100.00")
    factory.subcontract_order(
        "SUB-DQ", vendor="WashCo", process="washing", quantity=100,
        rate_cents_per_piece="0.40",
    )
    factory.ok("subcontract-order receive", key="SUB-DQ", received=50, rejected=0)


# kind, summary key, legacy corruption that must fail the assertion
FAILING_ROWS = [
    ("dq_invoice_buyer_mismatch", "invoices_buyer_differs_from_order",
     "UPDATE invoices SET buyer_id = buyer_id + 100"),
    ("dq_invoice_status_paid", "invoices_status_disagrees_with_paid",
     "UPDATE invoices SET status = 'paid'"),
    ("dq_lc_amount_share", "lc_amounts_disagree_with_share",
     "UPDATE lc_milestones SET amount_cents = amount_cents + 50000"),
    ("dq_freight_quote_expired", "freight_quotes_active_past_validity",
     "UPDATE freight_quotes SET valid_until = '2026-01-01'"),
    ("dq_penalty_over_order", "penalties_beyond_order_value",
     "INSERT INTO penalty_accruals(code, po_id, week_no, days_late, amount_cents,"
     " accrued_date, waiver_reason, status, created_at) SELECT 'PEN-DQ', id, 1, 7,"
     " quantity * unit_price_cents + 1, '2026-04-01', '', 'accrued',"
     " '2026-04-01T00:00:00Z' FROM purchase_orders WHERE code = 'PO-1'"),
    ("dq_cost_actual_before_order", "cost_actuals_before_order_date",
     "UPDATE cost_actuals SET recorded_date = '2025-01-01'"),
    ("dq_incentive_payout_unearned", "incentive_payouts_without_pieces",
     "INSERT INTO incentive_payouts(code, scheme_id, line_id, operator_code, period,"
     " pieces, efficiency_bp, amount_cents, reason, status, created_at)"
     " SELECT 'PAY-DQ', s.id, l.id, 'OP-1', '2026-03', 0, 9000, 5000, '',"
     " 'calculated', '2026-04-01T00:00:00Z' FROM incentive_schemes s, sewing_lines l"
     " LIMIT 1"),
    ("dq_subcontract_unrated_received", "subcontract_received_without_rate",
     "UPDATE subcontract_orders SET rate_cents_per_piece = 0"),
]


@pytest.mark.parametrize(("kind", "key", "corruption"), FAILING_ROWS)
def test_finance_dq_assertions(
    factory: Cli, kind: str, key: str, corruption: str
) -> None:
    _seed_finance(factory)
    if kind == "dq_incentive_payout_unearned":
        factory.incentive_scheme("INC-DQ")
    clean = factory.ok("pipeline run", kind=kind, as_of="2026-05-01")
    assert clean["summary"]["assertion"] == "pass", clean
    assert clean["summary"][key] == 0
    _legacy(factory, corruption)
    failed = factory.negative("pipeline run", kind=kind, as_of="2026-05-01")
    assert failed["summary"]["assertion"] == "fail"
    assert failed["summary"][key] == 1
