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
        "b.currency, "
        "substr(po.ship_date, 1, 7) AS ship_month, po.status, COUNT(*) AS orders, "
        "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
        "FROM purchase_orders po JOIN buyers b ON b.id=po.buyer_id GROUP BY b.currency, "
        "ship_month, po.status ORDER BY ship_month, po.status",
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
        ) + reports(
        "sty-category-status-pipeline | Styles and mean SMV by category and status | SELECT "
        "category, status, COUNT(*) AS styles, dec_avg(smv_minutes, 2) AS mean_smv "
        "FROM styles GROUP BY category, status ORDER BY category, status",
        "sty-bom-kind-cost-mix | BOM lines, consumption and material cost by item kind | "
        "SELECT item_kind, COUNT(*) AS bom_lines, COUNT(DISTINCT style_id) AS styles, "
        "dec_avg(consumption, 4) AS mean_consumption, "
        "dec_round(dec_div(SUM(wastage_bp), COUNT(*)), 0) AS mean_wastage_bp, "
        "dec_round(dec_sum(dec_div(dec_mul(consumption, unit_cost_cents, "
        "10000 + wastage_bp), 10000)), 2) AS material_cost_cents "
        "FROM bom_lines GROUP BY item_kind "
        "ORDER BY material_cost_cents COLLATE DEC DESC, item_kind",
        "sty-operation-machine-load | Operations, SMV load and grade mix by machine | SELECT "
        "machine, COUNT(*) AS operations, COUNT(DISTINCT style_id) AS styles, "
        "dec_round(dec_sum(smv_minutes), 2) AS total_smv, "
        "dec_avg(smv_minutes, 4) AS mean_operation_smv, "
        + rt.pct("SUM(CASE WHEN grade = 'A' THEN 1 ELSE 0 END)", "COUNT(*)", "grade_a_share_pct")
        + "FROM operations GROUP BY machine ORDER BY total_smv COLLATE DEC DESC, machine",
        "sty-grade-measurement-spread | Grade rules, sizes and step spread by measurement | "
        "SELECT measurement, COUNT(*) AS rules, COUNT(DISTINCT style_id) AS styles, "
        "COUNT(DISTINCT size) AS sizes, dec_round(dec_min(base_value), 2) AS smallest_base, "
        "dec_round(dec_max(base_value), 2) AS largest_base, "
        "dec_avg(grade_step, 4) AS mean_grade_step "
        "FROM grade_rules GROUP BY measurement ORDER BY measurement",
        "sty-sample-kind-status | Samples, mean round and overdue count by kind and status | "
        "SELECT kind, status, COUNT(*) AS samples, "
        "dec_round(dec_div(SUM(round_no), COUNT(*)), 2) AS mean_round, "
        "SUM(CASE WHEN status IN ('sent','revise') AND due_date < :as_of THEN 1 ELSE 0 END) "
        "AS overdue FROM samples GROUP BY kind, status ORDER BY kind, status",
        "sty-fit-area-severity | Fit comments, open load and closure by area and severity | "
        "SELECT area, severity, COUNT(*) AS comments, "
        "SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_comments, "
        "SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) AS verified_comments, "
        + rt.pct("SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END)", "COUNT(*)",
                 "verified_share_pct")
        + "FROM fit_comments GROUP BY area, severity ORDER BY area, severity",
        "sty-barcode-colour-depth | Barcode assignments, styles and sizes by colour | SELECT "
        "colour, COUNT(*) AS assignments, COUNT(DISTINCT style_id) AS styles, "
        "COUNT(DISTINCT size) AS sizes, "
        "SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_assignments, "
        + rt.pct("SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END)", "COUNT(*)",
                 "active_share_pct")
        + "FROM barcode_assignments GROUP BY colour ORDER BY assignments DESC, colour",
        "sty-target-cost-band | Styles and open orders by target-cost band | SELECT "
        "CASE WHEN s.target_cost_cents = 0 THEN 'no_target' "
        "WHEN s.target_cost_cents <= 500 THEN 'le500' "
        "WHEN s.target_cost_cents <= 1000 THEN '501-1000' ELSE 'over1000' END AS target_band, "
        "COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS open_orders, "
        "COALESCE(SUM(po.quantity), 0) AS open_pieces "
        "FROM styles s LEFT JOIN purchase_orders po ON po.style_id = s.id "
        "AND po.status IN ('confirmed','in_production') "
        "GROUP BY target_band ORDER BY MIN(s.target_cost_cents)",
        "sty-smv-category-profile | Style SMV spread and production count by category | "
        "SELECT category, COUNT(*) AS styles, dec_avg(smv_minutes, 2) AS mean_smv, "
        "dec_round(dec_min(smv_minutes), 2) AS smallest_smv, "
        "dec_round(dec_max(smv_minutes), 2) AS largest_smv, "
        "SUM(CASE WHEN status = 'production' THEN 1 ELSE 0 END) AS production_styles, "
        "SUM(CASE WHEN status IN ('approved','production') THEN 1 ELSE 0 END) "
        "AS approved_or_production FROM styles GROUP BY category ORDER BY category",
    )
)
