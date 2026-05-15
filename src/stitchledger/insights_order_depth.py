"""Order-depth insight reports: buyer book, matrix and tech pack.

The order, buyer, style and tech-pack questions over recorded
orders, matrices, amendments, BOM lines, operations, grade rules,
samples and barcodes: where value concentrates by currency and
terms, whether matrices fill their orders, and whether packs are
complete enough to cut. Percents divide in exact Decimal through
the shared fragments.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports

ORDER_DEPTH_REPORTS: tuple[Report, ...] = ( reports(
        "ord-currency-status-book | Orders, pieces and value by buyer currency and status | "
        "SELECT b.currency, po.status, COUNT(DISTINCT b.id) AS buyers, "
        "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
        "SUM(po.quantity * po.unit_price_cents) AS value_cents "
        "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
        "GROUP BY b.currency, po.status ORDER BY b.currency, po.status",
        "ord-ship-month-status | Orders, pieces and value by ship month and status | SELECT "
        "substr(ship_date, 1, 7) AS ship_month, status, COUNT(*) AS orders, "
        "SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents "
        "FROM purchase_orders GROUP BY ship_month, status ORDER BY ship_month, status",
        "ord-lead-time-band | Orders and mean unit price by order lead-time band | SELECT "
        "CASE WHEN julianday(ship_date) - julianday(order_date) <= 60 THEN 'le60' "
        "WHEN julianday(ship_date) - julianday(order_date) <= 90 THEN '61-90' "
        "ELSE 'over90' END AS lead_band, COUNT(*) AS orders, SUM(quantity) AS pieces, "
        "SUM(quantity * unit_price_cents) AS value_cents, "
        "dec_round(dec_div(SUM(quantity * unit_price_cents), SUM(quantity)), 0) "
        "AS mean_unit_price_cents FROM purchase_orders "
        "GROUP BY lead_band ORDER BY MIN(julianday(ship_date) - julianday(order_date))",
        "ord-penalty-rate-band | Open orders and weekly penalty exposure by penalty rate | "
        "SELECT penalty_bp_per_week, COUNT(*) AS open_orders, SUM(quantity) AS pieces, "
        "SUM(quantity * unit_price_cents) AS value_cents, "
        "dec_round(dec_div(SUM(quantity * unit_price_cents * penalty_bp_per_week), 10000), 0) "
        "AS weekly_exposure_cents FROM purchase_orders "
        "WHERE status IN ('confirmed','in_production') "
        "GROUP BY penalty_bp_per_week ORDER BY penalty_bp_per_week",
        "ord-matrix-cell-depth | Matrix colours, sizes and fill by order | SELECT "
        "po.code AS po, COUNT(DISTINCT pl.colour) AS colours, "
        "COUNT(DISTINCT pl.size) AS sizes, COUNT(pl.id) AS cells, "
        "COALESCE(SUM(pl.quantity), 0) AS matrix_quantity, po.quantity AS order_quantity, "
        + rt.pct("COALESCE(SUM(pl.quantity), 0)", "po.quantity", "matrix_fill_pct")
        + "FROM purchase_orders po LEFT JOIN po_lines pl ON pl.po_id = po.id "
        "GROUP BY po.id ORDER BY po.code",
        "ord-amendment-kind-status | Amendments and stated changes by kind and status | SELECT "
        "kind, status, COUNT(*) AS amendments, "
        "COALESCE(SUM(new_quantity), 0) AS stated_new_quantity, "
        "COALESCE(SUM(new_price_cents), 0) AS stated_new_price_cents "
        "FROM order_amendments GROUP BY kind, status ORDER BY kind, status",
        "buy-currency-terms-exposure | Open value and weighted terms by buyer currency | "
        "SELECT b.currency, COUNT(DISTINCT b.id) AS buyers, COUNT(po.id) AS open_orders, "
        "SUM(po.quantity * po.unit_price_cents) AS open_value_cents, "
        "dec_round(dec_div(SUM(po.quantity * po.unit_price_cents * b.payment_terms_days), "
        "SUM(po.quantity * po.unit_price_cents)), 2) AS weighted_terms_days "
        "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
        "WHERE po.status IN ('confirmed','in_production') "
        "GROUP BY b.currency ORDER BY open_value_cents DESC, b.currency",
        "buy-category-mix | Orders, pieces and value by buyer and style category | SELECT "
        "b.code AS buyer, s.category, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
        "SUM(po.quantity * po.unit_price_cents) AS value_cents "
        "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
        "JOIN styles s ON s.id = po.style_id "
        "GROUP BY b.code, s.category ORDER BY b.code, value_cents DESC, s.category",
        "buy-order-span | First and last order, span and book by buyer | SELECT "
        "b.code AS buyer, MIN(po.order_date) AS first_order, MAX(po.order_date) AS last_order, "
        "CAST(julianday(MAX(po.order_date)) - julianday(MIN(po.order_date)) AS INTEGER) "
        "AS span_days, COUNT(po.id) AS orders, COALESCE(SUM(po.quantity), 0) AS pieces, "
        "COALESCE(SUM(po.quantity * po.unit_price_cents), 0) AS value_cents "
        "FROM buyers b LEFT JOIN purchase_orders po ON po.buyer_id = b.id "
        "GROUP BY b.id ORDER BY b.code",
    )
)
