"""Operations reports: order load, material position and quality rates.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
each report binds the as-of date rather than reading the wall clock,
so a rerun for a past week reproduces the same rows.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

OPERATIONS_REPORTS: tuple[Report, ...] = reports(
    "buyer-ship-month-value | Open order value by buyer and ship month | SELECT b.code AS "
    "buyer, substr(po.ship_date, 1, 7) AS ship_month, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY b.code, ship_month ORDER BY ship_month, value_cents DESC LIMIT :limit",
    "style-smv-load-open | Open standard-minute load by style | SELECT s.code AS style, "
    "s.category, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "ROUND(SUM(po.quantity * CAST(s.smv_minutes AS REAL)), 2) AS smv_minutes, "
    "ROUND(SUM(po.quantity * CAST(s.smv_minutes AS REAL)) / 60.0, 2) AS smv_hours "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY s.code, s.category ORDER BY smv_minutes DESC LIMIT :limit",
    "colour-mix-open-orders | Open pieces by colour across the order book | SELECT "
    "pl.colour, COUNT(DISTINCT pl.po_id) AS orders, SUM(pl.quantity) AS pieces, "
    "ROUND(SUM(pl.quantity) * 100.0 / NULLIF((SELECT SUM(pl2.quantity) FROM po_lines pl2 "
    "JOIN purchase_orders po2 ON po2.id = pl2.po_id "
    "WHERE po2.status IN ('confirmed','in_production')), 0), 2) AS share_pct "
    "FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id "
    "WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY pl.colour ORDER BY pieces DESC LIMIT :limit",
    "bom-cost-by-style | Declared BOM material cost per piece by style | SELECT "
    "s.code AS style, COUNT(b.id) AS bom_lines, "
    "ROUND(SUM(CAST(b.consumption AS REAL) * b.unit_cost_cents "
    "* (1 + b.wastage_bp / 10000.0)), 2) AS material_cost_cents, "
    "s.target_cost_cents FROM styles s JOIN bom_lines b ON b.style_id = s.id "
    "GROUP BY s.code, s.target_cost_cents ORDER BY material_cost_cents DESC LIMIT :limit",
    "supplier-roll-quality-age | Roll quality and stock age by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, ROUND(SUM(CAST(length_m AS REAL)), 2) AS length_m, "
    "ROUND(SUM(points) * 100.0 / NULLIF(SUM(CAST(inspected_m AS REAL)), 0), 2) "
    "AS points_per_100m, MIN(received_date) AS oldest_received, "
    "SUM(CASE WHEN status = 'received' THEN 1 ELSE 0 END) AS uninspected_rolls "
    "FROM fabric_rolls WHERE supplier != '' GROUP BY supplier "
    "ORDER BY points_per_100m DESC LIMIT :limit",
    "gsm-spread-by-fabric | GSM spread across rolls of each fabric | SELECT fabric_code, "
    "COUNT(*) AS rolls, MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm, "
    "ROUND(AVG(gsm), 2) AS avg_gsm, MAX(gsm) - MIN(gsm) AS gsm_spread, "
    "ROUND(SUM(CAST(length_m AS REAL)), 2) AS length_m FROM fabric_rolls "
    "WHERE status NOT IN ('rejected','exhausted') GROUP BY fabric_code "
    "ORDER BY gsm_spread DESC, fabric_code LIMIT :limit",
    "reservation-cover-by-order | Held fabric metres per ordered piece | SELECT "
    "po.code AS po, po.quantity AS pieces, COUNT(r.id) AS reservations, "
    "ROUND(SUM(CAST(r.metres AS REAL)), 2) AS held_metres, "
    "ROUND(SUM(CAST(r.metres AS REAL)) / NULLIF(po.quantity, 0), 4) AS metres_per_piece, "
    "po.ship_date FROM purchase_orders po JOIN reservations r ON r.po_id = po.id "
    "WHERE r.status = 'held' AND po.status IN ('confirmed','in_production') "
    "GROUP BY po.code, po.quantity, po.ship_date "
    "ORDER BY po.ship_date, po.code LIMIT :limit",
    "cut-plan-plies-efficiency | Cut plan plies and efficiency by status | SELECT "
    "status, COUNT(*) AS cut_plans, SUM(planned_qty) AS planned_pieces, "
    "ROUND(AVG(plies), 2) AS avg_plies, ROUND(AVG(efficiency_bp) / 100.0, 2) "
    "AS avg_efficiency_pct, MIN(efficiency_bp) AS worst_efficiency_bp "
    "FROM cut_plans WHERE status != 'cancelled' GROUP BY status "
    "ORDER BY cut_plans DESC LIMIT :limit",
    "bundle-size-bands | Open bundles and pieces by bundle size band | SELECT "
    "CASE WHEN quantity <= 25 THEN 'small' WHEN quantity <= 50 THEN 'medium' "
    "ELSE 'large' END AS size_band, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "ROUND(AVG(quantity), 2) AS avg_bundle_size FROM bundles "
    "WHERE status = 'open' GROUP BY size_band ORDER BY pieces DESC LIMIT :limit",
    "line-hourly-defect-profile | Produced and defect rate by hour of shift | SELECT "
    "hour, COUNT(*) AS entries, SUM(produced) AS produced, SUM(defects) AS defects, "
    "ROUND(SUM(defects) * 100.0 / NULLIF(SUM(produced), 0), 2) AS dhu, "
    "ROUND(AVG(operators_present), 2) AS avg_operators FROM production_entries "
    "GROUP BY hour ORDER BY hour LIMIT :limit",
    "inspector-accept-rate | Closed inspection accept rate by inspector | SELECT "
    "inspector, COUNT(*) AS closed_lots, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted_lots, "
    "ROUND(SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) * 100.0 "
    "/ NULLIF(COUNT(*), 0), 2) AS accept_pct, SUM(sample_size) AS sampled_pieces, "
    "SUM(defects_found) AS defects_found FROM inspections "
    "WHERE status = 'closed' AND inspector != '' GROUP BY inspector "
    "ORDER BY closed_lots DESC, inspector LIMIT :limit",
    "defect-severity-by-month | Defect counts by month and severity | SELECT "
    "substr(i.inspected_date, 1, 7) AS month, dr.severity, "
    "COUNT(DISTINCT i.id) AS inspections, SUM(dr.count) AS defects "
    "FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id "
    "WHERE i.inspected_date != '' GROUP BY month, dr.severity "
    "ORDER BY month DESC, dr.severity LIMIT :limit",
)
