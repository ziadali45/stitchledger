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
    "dec_round(dec_div(dec_mul(points, 100), inspected_m), 2) AS points_per_100m "
    "FROM fabric_rolls WHERE inspected_m COLLATE DEC > '0' "
    "AND dec_div(dec_mul(points, 100), inspected_m) COLLATE DEC > '40' "
    "ORDER BY points_per_100m COLLATE DEC DESC LIMIT :limit",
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
) + reports(
    "cartons-unweighed | Packed cartons with no declared gross weight | SELECT c.code AS carton, "
    "po.code AS po, c.quantity, c.colour FROM cartons c "
    "JOIN purchase_orders po ON po.id = c.po_id "
    "WHERE c.gross_weight_kg COLLATE DEC <= '0' AND c.status != 'held' "
    "ORDER BY po.code, c.code LIMIT :limit",
    "shipments-late-booked | Booked shipments whose ship date has passed | SELECT s.code AS "
    "shipment, po.code AS po, s.ship_date, s.method, s.quantity, "
    "CAST(julianday(:as_of) - julianday(s.ship_date) AS INTEGER) AS days_late "
    "FROM shipments s JOIN purchase_orders po ON po.id = s.po_id "
    "WHERE s.status = 'booked' AND s.ship_date < :as_of "
    "ORDER BY days_late DESC, s.code LIMIT :limit",
    "invoices-overdue-buyers | Overdue outstanding balance by buyer | SELECT b.code AS buyer, "
    "COUNT(i.id) AS invoices, SUM(i.amount_cents - i.paid_cents) AS outstanding_cents, "
    "MIN(i.due_date) AS oldest_due FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
    "WHERE i.status IN ('issued','part_paid','overdue') AND i.due_date < :as_of "
    "GROUP BY b.code ORDER BY outstanding_cents DESC LIMIT :limit",
    "tna-blocked-owners | Blocked TNA tasks by owner with earliest planned date | SELECT "
    "COALESCE(NULLIF(owner, ''), 'unassigned') AS owner, COUNT(*) AS blocked, "
    "MIN(planned_date) AS earliest_planned FROM tna_tasks WHERE status = 'blocked' "
    "GROUP BY owner ORDER BY blocked DESC, owner LIMIT :limit",
    "findings-critical-open | Open critical and major audit findings by due date | SELECT code, "
    "category, severity, due_date, CAST(julianday(due_date) - julianday(:as_of) AS INTEGER) "
    "AS days_to_due FROM audit_findings WHERE status = 'open' "
    "AND severity IN ('critical','major') ORDER BY due_date, code LIMIT :limit",
    "samples-rounds-high | Styles with samples at round three or beyond | SELECT s.code AS style, "
    "sm.kind, MAX(sm.round_no) AS highest_round, COUNT(*) AS samples FROM samples sm "
    "JOIN styles s ON s.id = sm.style_id WHERE sm.round_no >= 3 "
    "GROUP BY s.code, sm.kind ORDER BY highest_round DESC, s.code LIMIT :limit",
    "bookings-cutoff-week | Active bookings with cutoff inside seven days | SELECT sb.code AS "
    "booking, po.code AS po, sb.cutoff_date, sb.container_type, "
    "CAST(julianday(sb.cutoff_date) - julianday(:as_of) AS INTEGER) AS days_to_cutoff "
    "FROM shipment_bookings sb JOIN purchase_orders po ON po.id = sb.po_id "
    "WHERE sb.status = 'booked' AND sb.cutoff_date >= :as_of "
    "AND sb.cutoff_date <= date(:as_of, '+7 days') ORDER BY sb.cutoff_date, sb.code LIMIT :limit",
    "freight-quotes-expired-active | Active freight quotes past their validity date | SELECT code, "
    "rate_cents_per_cbm, transit_days, valid_until FROM freight_quotes "
    "WHERE status = 'active' AND valid_until < :as_of ORDER BY valid_until, code LIMIT :limit",
    "penalty-accruals-open-value | Accrued late penalty still open by order | SELECT po.code AS "
    "po, COUNT(pa.id) AS accruals, SUM(pa.amount_cents) AS accrued_cents, "
    "MAX(pa.accrued_date) AS latest_accrual FROM penalty_accruals pa "
    "JOIN purchase_orders po ON po.id = pa.po_id WHERE pa.status = 'accrued' "
    "GROUP BY po.code ORDER BY accrued_cents DESC LIMIT :limit",
    "debit-notes-unpaid-age | Debit notes with unpaid balance by age | SELECT dn.code AS note, "
    "po.code AS po, dn.amount_cents - dn.paid_cents AS unpaid_cents, dn.issued_date, "
    "CAST(julianday(:as_of) - julianday(dn.issued_date) AS INTEGER) AS age_days "
    "FROM debit_notes dn JOIN purchase_orders po ON po.id = dn.po_id "
    "WHERE dn.amount_cents > dn.paid_cents AND dn.status != 'written_off' "
    "ORDER BY age_days DESC, dn.code LIMIT :limit",
    "machines-maintenance-due | Scheduled maintenance due within fourteen days | SELECT "
    "mj.code AS job, m.code AS machine, m.kind, mj.scheduled_date, "
    "CAST(julianday(mj.scheduled_date) - julianday(:as_of) AS INTEGER) AS days_to_due "
    "FROM maintenance_jobs mj JOIN machines m ON m.id = mj.machine_id "
    "WHERE mj.status = 'scheduled' AND mj.scheduled_date <= date(:as_of, '+14 days') "
    "ORDER BY mj.scheduled_date, mj.code LIMIT :limit",
    "subcontract-late-open | Subcontract orders past due with quantity outstanding | SELECT "
    "so.code AS subcontract, so.vendor, so.process, so.quantity, so.received_qty, "
    "so.quantity - so.received_qty AS outstanding, so.due_date, "
    "CAST(julianday(:as_of) - julianday(so.due_date) AS INTEGER) AS days_late "
    "FROM subcontract_orders so WHERE so.status NOT IN ('closed','cancelled') "
    "AND so.due_date < :as_of AND so.received_qty < so.quantity "
    "ORDER BY days_late DESC, so.code LIMIT :limit",
)
