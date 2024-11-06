"""Risk reports: ageing, outliers and overdue work across the factory.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
each report answers one weekly-meeting question with the as-of date
bound, never the wall clock, so a rerun for a past week reproduces.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

RISK_REPORTS: tuple[Report, ...] = reports(
    "orders-shipping-30d | Open orders shipping within thirty days of as-of | SELECT code AS po, "
    "ship_date, quantity, CAST(julianday(ship_date) - julianday(:as_of) AS INTEGER) AS "
    "days_to_ship FROM purchase_orders WHERE status IN ('confirmed','in_production') "
    "AND ship_date >= :as_of AND ship_date <= date(:as_of, '+30 days') "
    "ORDER BY ship_date, code LIMIT :limit",
    "orders-overdue-ship | Open orders already past their ship date | SELECT code AS po, "
    "ship_date, quantity, CAST(julianday(:as_of) - julianday(ship_date) AS INTEGER) AS "
    "days_late, quantity * unit_price_cents AS value_cents FROM purchase_orders "
    "WHERE status IN ('confirmed','in_production') AND ship_date < :as_of "
    "ORDER BY days_late DESC, code LIMIT :limit",
    "buyer-open-value-share | Open order value share by buyer | SELECT b.code AS buyer, "
    "COUNT(po.id) AS orders, SUM(po.quantity * po.unit_price_cents) AS value_cents, "
    "ROUND(SUM(po.quantity * po.unit_price_cents) * 100.0 / NULLIF((SELECT "
    "SUM(quantity * unit_price_cents) FROM purchase_orders WHERE status IN "
    "('confirmed','in_production')), 0), 2) AS share_pct FROM buyers b "
    "JOIN purchase_orders po ON po.buyer_id = b.id "
    "WHERE po.status IN ('confirmed','in_production') GROUP BY b.code "
    "ORDER BY value_cents DESC LIMIT :limit",
    "style-open-quantity | Open pieces by style and category | SELECT s.code AS style, "
    "s.category, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "MIN(po.ship_date) AS next_ship FROM styles s JOIN purchase_orders po "
    "ON po.style_id = s.id WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY s.code, s.category ORDER BY pieces DESC LIMIT :limit",
    "fabric-uninspected-ageing | Received rolls still uninspected, oldest first | SELECT code, "
    "fabric_code, colour, length_m, received_date, "
    "CAST(julianday(:as_of) - julianday(received_date) AS INTEGER) AS age_days "
    "FROM fabric_rolls WHERE status = 'received' AND received_date != '' "
    "ORDER BY age_days DESC, code LIMIT :limit",
    "rolls-points-outliers | Inspected rolls over forty points per hundred metres | SELECT code, "
    "fabric_code, supplier, inspected_m, points, "
    "ROUND(points * 100.0 / NULLIF(CAST(inspected_m AS REAL), 0), 2) AS points_per_100m "
    "FROM fabric_rolls WHERE CAST(inspected_m AS REAL) > 0 "
    "AND points * 100.0 / CAST(inspected_m AS REAL) > 40 "
    "ORDER BY points_per_100m DESC LIMIT :limit",
    "reservations-stale-held | Held reservations on orders shipping within fourteen days | "
    "SELECT r.code AS reservation, po.code AS po, po.ship_date, r.metres, fr.code AS roll "
    "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
    "JOIN fabric_rolls fr ON fr.id = r.roll_id WHERE r.status = 'held' "
    "AND po.ship_date <= date(:as_of, '+14 days') ORDER BY po.ship_date, r.code LIMIT :limit",
    "cut-plans-low-efficiency | Cut plans under eighty percent marker efficiency | SELECT "
    "cp.code AS cut_plan, po.code AS po, cp.efficiency_bp, cp.planned_qty, cp.status "
    "FROM cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id "
    "WHERE cp.efficiency_bp < 8000 AND cp.status != 'cancelled' "
    "ORDER BY cp.efficiency_bp, cp.code LIMIT :limit",
    "bundles-stuck-stage | Open bundle pieces by stage and age of oldest bundle | SELECT stage, "
    "COUNT(*) AS bundles, SUM(quantity) AS pieces, MIN(created_at) AS oldest_created "
    "FROM bundles WHERE status = 'open' GROUP BY stage ORDER BY pieces DESC LIMIT :limit",
    "production-defect-days | Days with defects over five per hundred produced | SELECT "
    "sl.code AS line, pe.entry_date, SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
    "ROUND(SUM(pe.defects) * 100.0 / NULLIF(SUM(pe.produced), 0), 2) AS dhu "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code, pe.entry_date HAVING dhu > 5 "
    "ORDER BY pe.entry_date DESC, dhu DESC LIMIT :limit",
    "inspections-pending-ageing | Open inspections by kind with oldest creation | SELECT kind, "
    "COUNT(*) AS inspections, SUM(lot_size) AS lot_pieces, MIN(created_at) AS oldest_created "
    "FROM inspections WHERE status = 'open' GROUP BY kind ORDER BY inspections DESC LIMIT :limit",
    "rework-ageing-buckets | Open rework by age bucket | SELECT CASE WHEN "
    "julianday(:as_of) - julianday(opened_date) <= 7 THEN 'week' WHEN "
    "julianday(:as_of) - julianday(opened_date) <= 30 THEN 'month' ELSE 'over_month' END "
    "AS bucket, COUNT(*) AS orders, SUM(quantity) AS pieces FROM rework_orders "
    "WHERE status IN ('open','in_progress') GROUP BY bucket ORDER BY bucket LIMIT :limit",
)
