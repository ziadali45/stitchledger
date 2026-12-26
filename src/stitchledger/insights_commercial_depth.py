"""Commercial-depth insight reports: currency, terms and cover.

Receivables state their buyer currency instead of assuming one,
milestone and penalty positions state exact shares through the
shared percent fragments, and cost actuals meet order value so
margin is visible per order rather than only in aggregate.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

COMMERCIAL_DEPTH_REPORTS: tuple[Report, ...] = reports(
    declared_sql(
        "invoice-currency-exposure | Outstanding invoices by buyer currency | SELECT "
        "b.currency, COUNT(i.id) AS invoices, SUM(i.amount_cents - i.paid_cents) "
        "AS outstanding_cents, ",
        rt.pct(
            "SUM(i.amount_cents - i.paid_cents)",
            "(SELECT SUM(amount_cents - paid_cents) FROM invoices WHERE status != 'void')",
            "share_pct",
        ),
        "FROM invoices i JOIN buyers b ON b.id = i.buyer_id WHERE i.status != 'void' "
        "GROUP BY b.currency ORDER BY outstanding_cents DESC",
    ),
    "invoice-discount-window | Unpaid invoices due within ten days | SELECT "
    "i.code AS invoice, b.code AS buyer, b.currency, i.due_date, "
    "i.amount_cents - i.paid_cents AS outstanding_cents, "
    "CAST(julianday(i.due_date) - julianday(:as_of) AS INTEGER) AS days_to_due "
    + rt.INVOICE_BUYER_FROM
    + "WHERE i.status IN ('issued', 'part_paid') "
    "AND julianday(i.due_date) - julianday(:as_of) BETWEEN 0 AND 10 "
    "ORDER BY i.due_date, i.code",
    "lc-unclaimed-due-value | Due LC milestones not yet claimed by buyer | SELECT "
    "b.code AS buyer, COUNT(lc.id) AS milestones, SUM(lc.amount_cents) AS due_cents, "
    "MIN(lc.due_date) AS earliest_due FROM lc_milestones lc "
    "JOIN purchase_orders po ON po.id = lc.po_id JOIN buyers b ON b.id = po.buyer_id "
    "WHERE lc.status IN ('due', 'overdue') GROUP BY b.code ORDER BY due_cents DESC",
    "lc-claim-share-by-month | Claimed share of LC value by due month | SELECT "
    "substr(due_date, 1, 7) AS due_month, COUNT(*) AS milestones, "
    "SUM(amount_cents) AS scheduled_cents, "
    "SUM(CASE WHEN status IN ('claimed', 'paid') THEN amount_cents ELSE 0 END) "
    "AS claimed_cents, "
    + rt.pct(
        "SUM(CASE WHEN status IN ('claimed', 'paid') THEN amount_cents ELSE 0 END)",
        "SUM(amount_cents)",
        "claimed_pct",
    )
    + "FROM lc_milestones GROUP BY due_month ORDER BY due_month DESC",
    "freight-lane-rate-spread | Best and worst active freight rate by lane | SELECT "
    "origin, destination, method, COUNT(*) AS quotes, "
    "MIN(rate_cents_per_cbm) AS best_rate_cents, MAX(rate_cents_per_cbm) "
    "AS worst_rate_cents, "
    + rt.bp(
        "MAX(rate_cents_per_cbm) - MIN(rate_cents_per_cbm)", "MIN(rate_cents_per_cbm)", "spread_bp"
    )
    + "FROM freight_quotes WHERE status = 'active' AND valid_until >= :as_of "
    "GROUP BY origin, destination, method ORDER BY spread_bp DESC",
    declared_sql(
        "freight-booking-method-mix | Shipment bookings by method with share | SELECT "
        "method, COUNT(*) AS bookings, ",
        rt.pct("COUNT(*)", "(SELECT COUNT(*) FROM shipment_bookings)", "share_pct"),
        ", SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled "
        "FROM shipment_bookings GROUP BY method ORDER BY bookings DESC",
    ),
    "penalty-accrual-velocity | Penalty accruals and waivers by month | SELECT "
    "substr(accrued_date, 1, 7) AS accrued_month, COUNT(*) AS accruals, "
    "SUM(amount_cents) AS accrued_cents, "
    "SUM(CASE WHEN status = 'waived' THEN amount_cents ELSE 0 END) AS waived_cents, "
    + rt.pct(
        "SUM(CASE WHEN status = 'waived' THEN amount_cents ELSE 0 END)",
        "SUM(amount_cents)",
        "waived_pct",
    )
    + "FROM penalty_accruals GROUP BY accrued_month ORDER BY accrued_month DESC",
    "debit-note-settlement-share | Debit note recovery by issued month | SELECT "
    "substr(issued_date, 1, 7) AS issued_month, COUNT(*) AS notes, "
    "SUM(amount_cents) AS issued_cents, SUM(paid_cents) AS recovered_cents, "
    + rt.pct("SUM(paid_cents)", "SUM(amount_cents)", "recovered_pct")
    + "FROM debit_notes GROUP BY issued_month ORDER BY issued_month DESC",
    "order-margin-after-actuals | Order value less recorded cost actuals | SELECT "
    "po.code AS po, b.code AS buyer, po.quantity * po.unit_price_cents AS value_cents, "
    "COALESCE(SUM(ca.amount_cents), 0) AS actual_cost_cents, "
    "po.quantity * po.unit_price_cents - COALESCE(SUM(ca.amount_cents), 0) "
    "AS margin_cents, "
    + rt.pct(
        "po.quantity * po.unit_price_cents - COALESCE(SUM(ca.amount_cents), 0)",
        "po.quantity * po.unit_price_cents",
        "margin_pct",
    )
    + rt.ORDER_BUYER_FROM
    + "LEFT JOIN cost_actuals ca ON ca.po_id = po.id "
    "GROUP BY po.id ORDER BY margin_pct, po.code",
    "buyer-terms-weighted-exposure | Outstanding weighted by payment terms | SELECT "
    "b.code AS buyer, b.payment_terms_days, "
    + rt.INVOICE_OUTSTANDING_SUM_COMMA
    + "dec_round(dec_div(SUM((i.amount_cents - i.paid_cents) * b.payment_terms_days), "
    "SUM(i.amount_cents - i.paid_cents)), 1) AS weighted_terms_days "
    + rt.INVOICE_BUYER_FROM
    + "WHERE i.status IN ('issued', 'part_paid', 'overdue') "
    "GROUP BY b.id ORDER BY outstanding_cents DESC",
    "subcontract-payable-by-vendor | Payable for received subcontract work | SELECT "
    "vendor, COUNT(*) AS orders, SUM(received_qty) AS received, "
    "SUM(rejected_qty) AS rejected, "
    "SUM(received_qty * rate_cents_per_piece) AS payable_cents, "
    + rt.pct("SUM(rejected_qty)", "SUM(received_qty) + SUM(rejected_qty)", "reject_pct")
    + "FROM subcontract_orders WHERE status != 'cancelled' "
    "GROUP BY vendor ORDER BY payable_cents DESC",
    declared_sql(
        "incentive-payout-status-share | Incentive payout value by status and period | SELECT "
        "period, status, COUNT(*) AS payouts, SUM(amount_cents) AS amount_cents, ",
        rt.pct(
            "SUM(amount_cents)",
            "(SELECT SUM(amount_cents) FROM incentive_payouts ip2 "
            "WHERE ip2.period = incentive_payouts.period)",
            "share_pct",
        ),
        "FROM incentive_payouts GROUP BY period, status ORDER BY period DESC, status",
    ),
    declared_sql(
        "open-order-value-by-currency | Open order value by buyer currency | SELECT "
        "b.currency, COUNT(po.id) AS orders, " + rt.ORDER_VALUE_SUM_COMMA,
        rt.pct(
            "SUM(po.quantity * po.unit_price_cents)",
            "(SELECT SUM(po2.quantity * po2.unit_price_cents) FROM purchase_orders po2 "
            "WHERE po2.status IN ('confirmed', 'in_production'))",
            "share_pct",
        ),
        rt.ORDER_BUYER_FROM,
        rt.CONFIRMED_ORDER_FILTER,
        "GROUP BY b.currency ORDER BY value_cents DESC",
    ),
    "invoice-partial-payment-profile | Part-paid invoices and paid share by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS part_paid_invoices, "
    "SUM(i.amount_cents) AS invoiced_cents, SUM(i.paid_cents) AS paid_cents, "
    + rt.pct("SUM(i.paid_cents)", "SUM(i.amount_cents)", "paid_pct")
    + rt.INVOICE_BUYER_FROM
    + "WHERE i.status = 'part_paid' GROUP BY b.id ORDER BY paid_pct, b.code",
    "booking-cutoff-risk-by-carrier | Bookings with cutoff inside seven days | SELECT "
    "carrier, COUNT(*) AS bookings, MIN(cutoff_date) AS earliest_cutoff, "
    "SUM(CASE WHEN cutoff_date < :as_of THEN 1 ELSE 0 END) AS cutoff_passed "
    "FROM shipment_bookings WHERE status IN ('booked', 'confirmed') "
    "AND julianday(cutoff_date) - julianday(:as_of) <= 7 "
    "GROUP BY carrier ORDER BY earliest_cutoff, carrier",
)
