"""Operations boards: cash timing, supplier quality, cartons and TNA float.

These boards read the same ledgers the transactional commands write,
aggregating in SQL with stated thresholds, so the weekly operations
meeting argues from one set of numbers.
"""

from __future__ import annotations

from stitchledger.boards import board_row
from stitchledger.report_types import OPEN_PO_WHERE
from stitchledger.sql_fragments import declared_sql

cash_gap_board = board_row(
    "cash_gap_board",
    "WITH RECURSIVE slots(slot) AS ("
    " SELECT 0 UNION ALL SELECT slot + 1 FROM slots WHERE slot + 1 < ?),"
    " cash AS (SELECT MAX(0, CAST((julianday(i.due_date) - julianday(?)) / 7"
    "     AS INTEGER)) AS slot, b.currency,"
    "   SUM(i.amount_cents - i.paid_cents) AS cash_due_cents,"
    "   COUNT(*) AS invoices_due FROM invoices i"
    "  JOIN buyers b ON b.id = i.buyer_id"
    "  WHERE i.status IN ('issued', 'part_paid', 'overdue')"
    "  AND i.due_date < date(?, ?) GROUP BY slot, b.currency),"
    " shipping AS (SELECT MAX(0, CAST((julianday(po.ship_date) - julianday(?)) / 7"
    "     AS INTEGER)) AS slot, b.currency,"
    "   SUM(po.quantity * po.unit_price_cents) AS shipping_value_cents,"
    "   COUNT(*) AS orders_shipping FROM purchase_orders po"
    "  JOIN buyers b ON b.id = po.buyer_id"
    "  WHERE po.status IN ('confirmed', 'in_production')"
    "  AND po.ship_date < date(?, ?) GROUP BY slot, b.currency),"
    " currencies AS (SELECT currency FROM cash"
    "  UNION SELECT currency FROM shipping)"
    " SELECT slots.slot AS slot, currencies.currency,"
    " COALESCE(cash.cash_due_cents, 0) AS cash_due_cents,"
    " COALESCE(cash.invoices_due, 0) AS invoices_due,"
    " COALESCE(shipping.shipping_value_cents, 0) AS shipping_value_cents,"
    " COALESCE(shipping.orders_shipping, 0) AS orders_shipping,"
    " SUM(COALESCE(cash.cash_due_cents, 0)"
    "   - COALESCE(shipping.shipping_value_cents, 0))"
    "   OVER (PARTITION BY currencies.currency"
    "     ORDER BY slots.slot ROWS UNBOUNDED PRECEDING)"
    "   AS cumulative_cents"
    " FROM slots CROSS JOIN currencies"
    " LEFT JOIN cash ON cash.slot = slots.slot"
    "   AND cash.currency = currencies.currency"
    " LEFT JOIN shipping ON shipping.slot = slots.slot"
    "   AND shipping.currency = currencies.currency"
    " ORDER BY slots.slot, currencies.currency",
    "week_start=date_plus(slot * 7); currency; cash_due_cents; invoices_due;"
    " shipping_value_cents; orders_shipping; cumulative_cents;"
    " state='gap' if cumulative_cents < 0 else 'funded'",
    "'funding_gap' if n_state('gap') else 'funded_horizon'",
    "weeks=weeks;"
    " total_cash_due_cents_by_currency=totals_by('currency', 'cash_due_cents');"
    " total_shipping_value_cents_by_currency="
    "   totals_by('currency', 'shipping_value_cents');"
    " gap_currency_weeks=n_state('gap')",
    params=("weeks", "as_of", "as_of", "horizon_modifier", "as_of", "as_of", "horizon_modifier"),
    board_params="weeks:int=8:1..26",
    derive="horizon_modifier=day_modifier(7 * weeks, '+')",
    doc="""Weekly cash in from due invoices against order value shipping.

    Outstanding invoice balance lands in its due week; open order
    value lands in its ship week as the work that must be funded
    before it can invoice. Rows, cumulative and totals group by
    buyer currency, so cash due in one currency never funds
    shipping value in another at an unstated exchange rate. A
    currency-week whose shipping value exceeds cash due by more
    than that currency's cumulative surplus is a funding gap.
    """,
)


supplier_roll_quality = board_row(
    "supplier_roll_quality",
    "SELECT CASE WHEN supplier = '' THEN 'unnamed' ELSE supplier END"
    "   AS supplier,"
    " COUNT(*) AS rolls,"
    " SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected,"
    " SUM(CASE WHEN status = 'received' THEN 1 ELSE 0 END) AS awaiting,"
    " dec_sum(inspected_m) AS inspected_total,"
    " SUM(points) AS points"
    " FROM fabric_rolls GROUP BY supplier ORDER BY supplier",
    "supplier; rolls; rejected; awaiting_inspection=awaiting;"
    " _inspected=dec(inspected_total) if inspected_total else dec(0);"
    " inspected_m=q(_inspected, '0.001');"
    " _rate=points * 100 / _inspected if _inspected > 0 else None;"
    " points_per_100m=q(_rate) if _rate is not None else None;"
    " rejected_pct=pct_text(rejected, rolls);"
    " state='review' if _rate is not None and _rate > 40"
    "   else 'watch' if rejected and rejected / rolls > dec('0.1')"
    "   else 'clean'",
    "'supplier_review' if n_state('review')"
    " else 'supplier_watch' if n_state('watch') else 'suppliers_clean'",
    "suppliers=len(entries); review=n_state('review'); watch=n_state('watch')",
    doc="""Fabric supplier quality from roll inspection points and rejects.

    Points per hundred inspected metres is the four-point system's
    comparable rate; rejected share and uninspected backlog sit
    beside it so a supplier cannot look clean by shipping rolls that
    nobody has inspected yet. Above forty points is review territory.
    """,
)


carton_cube_board = board_row(
    "carton_cube_board",
    "SELECT po.code AS po, COUNT(*) AS cartons, SUM(c.quantity) AS pieces,"
    " dec_sum(c.gross_weight_kg) AS gross_total,"
    " dec_max(c.gross_weight_kg) AS heaviest_total,"
    " SUM(CASE WHEN c.gross_weight_kg COLLATE DEC > '25' THEN 1 ELSE 0 END)"
    "   AS overweight,"
    " SUM(CASE WHEN c.gross_weight_kg COLLATE DEC <= '0' THEN 1 ELSE 0 END)"
    "   AS unweighed"
    " FROM cartons c JOIN purchase_orders po ON po.id = c.po_id"
    " WHERE po.status IN ('confirmed', 'in_production') AND c.status != 'held'"
    " GROUP BY po.code ORDER BY po.code",
    "po; cartons; pieces;"
    " _gross=dec(gross_total) if gross_total else dec(0);"
    " gross_kg=q(_gross, '0.001');"
    " kg_per_piece=q(_gross / pieces, '0.0001') if pieces else None;"
    " heaviest_kg=q(dec(heaviest_total), '0.001')"
    "   if heaviest_total else q(dec(0), '0.001');"
    " overweight_cartons=overweight; unweighed_cartons=unweighed;"
    " state='overweight' if overweight"
    "   else 'unweighed' if unweighed else 'within_limits'",
    "'carton_review' if n_state('overweight') + n_state('unweighed') else 'cartons_within_limits'",
    "orders_packed=len(entries);"
    " flagged=n_state('overweight') + n_state('unweighed');"
    " total_cartons=total('cartons')",
    doc="""Packed carton weight discipline by open order.

    Kilograms per piece exposes cartons packed far from the order's
    own average: heavy cartons risk buyer chargebacks and light ones
    waste freight cube. Orders whose heaviest carton exceeds the
    25 kg handling limit, or with unweighed cartons, are flagged.
    """,
)


tna_float_board = board_row(
    "tna_float_board",
    declared_sql(
        "SELECT po.code AS po, po.ship_date,"
        " COUNT(t.id) AS pending_tasks,"
        " SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
        " MAX(t.planned_date) AS latest_planned,"
        " MIN(t.planned_date) AS next_planned,"
        " CAST(julianday(po.ship_date) - julianday(MAX(t.planned_date)) AS INTEGER)"
        "   AS float_days,"
        " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship"
        " FROM purchase_orders po JOIN tna_tasks t ON t.po_id = po.id",
        OPEN_PO_WHERE,
        " AND t.status IN ('pending', 'blocked')"
        " GROUP BY po.code, po.ship_date ORDER BY float_days, po.code",
    ),
    "po; ship_date; days_to_ship; pending_tasks; blocked_tasks;"
    " next_planned; latest_planned; float_days;"
    " state='negative_float' if float_days < 0"
    "   else 'tight_float' if float_days <= 7 or blocked_tasks"
    "   else 'comfortable'",
    "'float_negative' if n_state('negative_float')"
    " else 'float_tight' if n_state('tight_float') else 'float_ok'",
    "orders_with_pending_tna=len(entries);"
    " negative_float=n_state('negative_float');"
    " tight_float=n_state('tight_float')",
    doc="""Float left in each open order's time-and-action calendar.

    Float is days from the latest planned pending task to the ship
    date; negative float means the calendar itself already promises
    shipment after the ship date. Blocked tasks consume float first,
    so they are counted beside the float they threaten.
    """,
)
