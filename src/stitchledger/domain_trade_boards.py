"""Trade boards: freight quotes, booking cutoffs, LC milestones, penalties.

Export trade runs on validity dates and claim deadlines: quotes
expire, cutoffs pass, LC milestones go unclaimed and penalty
accruals convert into debit notes. These boards keep those clocks
in one dated envelope beside the production boards.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.boards import board_row
from stitchledger.sql_fragments import declared_sql

freight_quote_board = board_row(
    "freight_quote_board",
    "SELECT origin, destination, method, COUNT(*) AS quotes,"
    " COUNT(DISTINCT carrier) AS carriers,"
    " MIN(rate_cents_per_cbm) AS cheapest,"
    " MAX(rate_cents_per_cbm) AS dearest,"
    " MIN(transit_days) AS fastest_transit_days,"
    " SUM(CASE WHEN valid_until >= ? AND valid_until <= date(?, ?)"
    "     THEN 1 ELSE 0 END) AS expiring_soon,"
    " SUM(CASE WHEN valid_until < ? THEN 1 ELSE 0 END) AS already_expired"
    " FROM freight_quotes WHERE status = 'active'"
    " GROUP BY origin, destination, method"
    " ORDER BY origin, destination, method",
    "origin; destination; method; quotes; carriers;"
    " cheapest_rate_cents_per_cbm=cheapest;"
    " dearest_rate_cents_per_cbm=dearest;"
    " spread_pct=pct_text(dearest - cheapest, cheapest) if cheapest else None;"
    " fastest_transit_days; expiring_soon; already_expired",
    "'quotes_stale' if total('already_expired') else 'quotes_current'",
    "expiring_days=expiring_days; lanes=len(entries); already_expired=total('already_expired')",
    params=("as_of", "as_of", "expiring_window", "as_of"),
    board_params="expiring_days:int=14:0..180",
    derive="expiring_window=day_modifier(expiring_days, '+')",
    doc="""Active freight quotes by lane and method with rate spread.

    The cheapest quote on a lane is only usable while valid; spread
    between cheapest and dearest active rate prices carrier choice,
    and quotes expiring inside the window are counted before the
    lane goes unpriced mid-booking.
    """,
)


booking_cutoff_board = board_row(
    "booking_cutoff_board",
    "SELECT carrier, method, COUNT(*) AS bookings,"
    " COUNT(DISTINCT po_id) AS orders,"
    " MIN(cutoff_date) AS nearest_cutoff,"
    " SUM(CASE WHEN cutoff_date < ? THEN 1 ELSE 0 END) AS cutoff_passed,"
    " SUM(CASE WHEN cutoff_date >= ?"
    "     AND cutoff_date <= date(?, '+7 days') THEN 1 ELSE 0 END)"
    "   AS cutoff_within_week"
    " FROM shipment_bookings"
    " WHERE status IN ('booked', 'confirmed')"
    " AND cutoff_date <= date(?, ?)"
    " GROUP BY carrier, method ORDER BY nearest_cutoff, carrier, method",
    "carrier; method; bookings; orders; nearest_cutoff; cutoff_passed; cutoff_within_week",
    "'cutoff_missed' if total('cutoff_passed') else 'cutoffs_ahead'",
    "horizon_days=horizon_days; carrier_methods=len(entries);"
    " cutoff_passed=total('cutoff_passed');"
    " cutoff_within_week=total('cutoff_within_week')",
    params=("as_of", "as_of", "as_of", "as_of", "horizon_window"),
    board_params="horizon_days:int=21:1..180",
    derive="horizon_window=day_modifier(horizon_days, '+')",
    doc="""Open bookings whose cargo cutoff falls inside the horizon.

    Cutoff, not sailing date, is the factory's deadline: cartons
    must be packed, inspected and trucked before it. Bookings are
    grouped by carrier and method with the nearest cutoff named,
    and overdue cutoffs on unshipped bookings count separately.
    """,
)


lc_milestone_board = board_row(
    "lc_milestone_board",
    "SELECT po.code AS po, b.currency, COUNT(*) AS milestones,"
    " SUM(m.amount_cents) AS amount_cents,"
    " SUM(CASE WHEN m.due_date < ? THEN m.amount_cents ELSE 0 END)"
    "   AS overdue_cents,"
    " MIN(m.due_date) AS earliest_due,"
    " SUM(CASE WHEN m.status = 'claimed' THEN m.amount_cents ELSE 0 END)"
    "   AS claimed_cents"
    " FROM lc_milestones m JOIN purchase_orders po ON po.id = m.po_id"
    " JOIN buyers b ON b.id = po.buyer_id"
    " WHERE m.status IN ('pending', 'due', 'claimed', 'overdue')"
    " AND m.due_date <= date(?, ?)"
    " GROUP BY po.code, b.currency"
    " ORDER BY b.currency, overdue_cents DESC, po.code",
    "po; currency; milestones; amount_cents; overdue_cents; claimed_cents; earliest_due",
    "'lc_claims_overdue' if any_positive('overdue_cents') else 'lc_claims_current'",
    "horizon_days=horizon_days; orders=len(entries);"
    " overdue_cents_by_currency=totals_by('currency', 'overdue_cents')",
    params=("as_of", "as_of", "horizon_window"),
    board_params="horizon_days:int=30:1..366",
    derive="horizon_window=day_modifier(horizon_days, '+')",
    doc="""Unpaid letter-of-credit milestones due inside the horizon, by order.

    Milestone cash follows documents and shipment events; overdue
    milestones are money earned but not claimed. Amounts group by
    purchase order in its buyer currency, largest claim first
    within each currency, and the overdue total states per-currency
    sums; the verdict is presence-based.
    """,
)


penalty_exposure_board = board_row(
    "penalty_exposure_board",
    declared_sql(
        "SELECT po.code AS po, b.currency,"
        " COALESCE((SELECT SUM(a.amount_cents) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id AND a.status = 'accrued'), 0)"
        "   AS accrued_cents,"
        " COALESCE((SELECT SUM(a.amount_cents) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id AND a.status = 'waived'), 0) AS waived_cents,"
        " COALESCE((SELECT MAX(a.days_late) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id), 0) AS max_days_late,"
        " COALESCE((SELECT SUM(d.amount_cents - d.paid_cents) FROM debit_notes d"
        "   WHERE d.po_id = po.id"
        "   AND d.status IN ('issued', 'accepted', 'disputed')), 0)"
        "   AS debit_outstanding_cents,"
        " COALESCE((SELECT COUNT(*) FROM debit_notes d"
        "   WHERE d.po_id = po.id AND d.status = 'disputed'), 0) AS disputed_notes",
        rt.ORDER_FROM,
        " JOIN buyers b ON b.id = po.buyer_id"
        " WHERE EXISTS (SELECT 1 FROM penalty_accruals a WHERE a.po_id = po.id)"
        "    OR EXISTS (SELECT 1 FROM debit_notes d WHERE d.po_id = po.id)"
        " ORDER BY b.currency,"
        "   accrued_cents + debit_outstanding_cents DESC, po.code",
    ),
    "po; currency; accrued_cents; waived_cents; max_days_late;"
    " debit_outstanding_cents; disputed_notes;"
    " total_exposure_cents=accrued_cents + debit_outstanding_cents",
    "'penalty_exposure_open' if any_positive('total_exposure_cents') else 'penalty_exposure_clear'",
    "orders=len(entries);"
    " total_exposure_cents_by_currency=totals_by('currency', 'total_exposure_cents')",
    doc="""Late-delivery penalty accruals and debit notes outstanding by order.

    Accruals estimate exposure week by week; debit notes convert it
    into deductions buyers actually take. Outstanding exposure adds
    still-accrued amounts to unpaid debit-note balances; invoiced
    accruals are excluded because the debit note already carries
    them, and waived amounts stay visible but out of the total.
    Each order states its buyer currency and the board total groups
    by it; the verdict is presence-based.
    """,
)
