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
    "dec_round(dec_sum(dec_mul(po.quantity, s.smv_minutes)), 2) AS smv_minutes, "
    "dec_round(dec_div(dec_sum(dec_mul(po.quantity, s.smv_minutes)), 60), 2) AS smv_hours "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY s.code, s.category ORDER BY smv_minutes COLLATE DEC DESC LIMIT :limit",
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
    "dec_round(dec_sum(dec_div(dec_mul(b.consumption, b.unit_cost_cents, "
    "10000 + b.wastage_bp), 10000)), 2) AS material_cost_cents, "
    "s.target_cost_cents FROM styles s JOIN bom_lines b ON b.style_id = s.id "
    "GROUP BY s.code, s.target_cost_cents ORDER BY material_cost_cents COLLATE DEC DESC "
    "LIMIT :limit",
    "supplier-roll-quality-age | Roll quality and stock age by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 2) AS length_m, "
    "dec_round(dec_div(dec_mul(SUM(points), 100), dec_sum(inspected_m)), 2) "
    "AS points_per_100m, MIN(received_date) AS oldest_received, "
    "SUM(CASE WHEN status = 'received' THEN 1 ELSE 0 END) AS uninspected_rolls "
    "FROM fabric_rolls WHERE supplier != '' GROUP BY supplier "
    "ORDER BY points_per_100m COLLATE DEC DESC LIMIT :limit",
    "gsm-spread-by-fabric | GSM spread across rolls of each fabric | SELECT fabric_code, "
    "COUNT(*) AS rolls, MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm, "
    "ROUND(AVG(gsm), 2) AS avg_gsm, MAX(gsm) - MIN(gsm) AS gsm_spread, "
    "dec_round(dec_sum(length_m), 2) AS length_m FROM fabric_rolls "
    "WHERE status NOT IN ('rejected','exhausted') GROUP BY fabric_code "
    "ORDER BY gsm_spread DESC, fabric_code LIMIT :limit",
    "reservation-cover-by-order | Held fabric metres per ordered piece | SELECT "
    "po.code AS po, po.quantity AS pieces, COUNT(r.id) AS reservations, "
    "dec_round(dec_sum(r.metres), 2) AS held_metres, "
    "dec_round(dec_div(dec_sum(r.metres), po.quantity), 4) AS metres_per_piece, "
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
) + reports(
    "rework-closure-cycle | Closed rework cycle days by defect code | SELECT defect_code, "
    "COUNT(*) AS closed_orders, SUM(quantity) AS pieces, "
    "ROUND(AVG(julianday(closed_date) - julianday(opened_date)), 2) AS avg_cycle_days, "
    "MAX(CAST(julianday(closed_date) - julianday(opened_date) AS INTEGER)) "
    "AS slowest_cycle_days FROM rework_orders "
    "WHERE status = 'closed' AND closed_date != '' GROUP BY defect_code "
    "ORDER BY avg_cycle_days DESC LIMIT :limit",
    "audit-finding-age-severity | Open audit findings by severity and age | SELECT "
    "severity, COUNT(*) AS findings, "
    "SUM(CASE WHEN due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "MIN(due_date) AS earliest_due, "
    "MAX(CAST(julianday(:as_of) - julianday(due_date) AS INTEGER)) AS max_days_overdue "
    "FROM audit_findings WHERE status = 'open' GROUP BY severity "
    "ORDER BY overdue DESC, severity LIMIT :limit",
    "invoice-collection-by-month | Invoiced, collected and outstanding by issue month | "
    "SELECT substr(issued_date, 1, 7) AS issue_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS invoiced_cents, SUM(paid_cents) AS collected_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents, "
    "ROUND(SUM(paid_cents) * 100.0 / NULLIF(SUM(amount_cents), 0), 2) AS collected_pct "
    "FROM invoices GROUP BY issue_month ORDER BY issue_month DESC LIMIT :limit",
    "cost-category-share | Recorded cost actuals by category with share | SELECT "
    "category, COUNT(*) AS entries, COUNT(DISTINCT po_id) AS orders, "
    "SUM(amount_cents) AS amount_cents, "
    "ROUND(SUM(amount_cents) * 100.0 / NULLIF((SELECT SUM(amount_cents) "
    "FROM cost_actuals), 0), 2) AS share_pct, MAX(recorded_date) AS latest_recorded "
    "FROM cost_actuals GROUP BY category ORDER BY amount_cents DESC LIMIT :limit",
    "debit-dispute-ageing | Disputed debit notes by buyer and age | SELECT "
    "b.code AS buyer, COUNT(dn.id) AS disputed_notes, "
    "SUM(dn.amount_cents - dn.paid_cents) AS disputed_cents, "
    "MIN(dn.issued_date) AS oldest_issued, "
    "MAX(CAST(julianday(:as_of) - julianday(dn.issued_date) AS INTEGER)) AS max_age_days "
    "FROM debit_notes dn JOIN purchase_orders po ON po.id = dn.po_id "
    "JOIN buyers b ON b.id = po.buyer_id WHERE dn.status = 'disputed' "
    "GROUP BY b.code ORDER BY disputed_cents DESC LIMIT :limit",
    "machine-age-downtime | Downtime and maintenance cost by machine age band | SELECT "
    "CASE WHEN julianday(:as_of) - julianday(m.installed_date) <= 1095 THEN 'under_3y' "
    "WHEN julianday(:as_of) - julianday(m.installed_date) <= 2555 THEN '3_to_7y' "
    "ELSE 'over_7y' END AS age_band, COUNT(DISTINCT m.id) AS machines, "
    "COUNT(j.id) AS jobs, COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes, "
    "COALESCE(SUM(j.cost_cents), 0) AS maintenance_cost_cents "
    "FROM machines m LEFT JOIN maintenance_jobs j "
    "ON j.machine_id = m.id AND j.status = 'done' "
    "WHERE m.status = 'active' GROUP BY age_band ORDER BY downtime_minutes DESC LIMIT :limit",
    "utility-cost-by-kind-month | Utility consumption and cost by kind and month | SELECT "
    "substr(r.reading_date, 1, 7) AS month, m.kind AS utility_kind, m.unit, "
    "COUNT(*) AS readings, dec_round(dec_sum(r.consumption), 4) AS consumption, "
    "SUM(r.cost_cents) AS cost_cents FROM meter_readings r "
    "JOIN utility_meters m ON m.id = r.meter_id WHERE r.status = 'recorded' "
    "GROUP BY month, m.kind, m.unit ORDER BY month DESC, cost_cents DESC LIMIT :limit",
    "subcontract-rate-spread-process | Subcontract piece-rate spread by process | SELECT "
    "process, COUNT(*) AS orders, COUNT(DISTINCT vendor) AS vendors, "
    "SUM(quantity) AS pieces, MIN(rate_cents_per_piece) AS cheapest_rate_cents, "
    "MAX(rate_cents_per_piece) AS dearest_rate_cents, "
    "ROUND(AVG(rate_cents_per_piece), 2) AS avg_rate_cents, "
    "SUM(quantity * rate_cents_per_piece) AS order_value_cents "
    "FROM subcontract_orders WHERE status != 'cancelled' GROUP BY process "
    "ORDER BY order_value_cents DESC LIMIT :limit",
    "booking-container-mix | Open bookings by method and container type | SELECT "
    "method, container_type, COUNT(*) AS bookings, COUNT(DISTINCT po_id) AS orders, "
    "MIN(cutoff_date) AS nearest_cutoff, MIN(etd) AS earliest_etd, MAX(eta) AS latest_eta "
    "FROM shipment_bookings WHERE status IN ('booked','confirmed','loaded') "
    "GROUP BY method, container_type ORDER BY bookings DESC LIMIT :limit",
    "lc-overdue-by-buyer | Overdue LC milestone value by buyer | SELECT b.code AS buyer, "
    "COUNT(m.id) AS milestones, COUNT(DISTINCT m.po_id) AS orders, "
    "SUM(m.amount_cents) AS overdue_cents, MIN(m.due_date) AS earliest_due, "
    "MAX(CAST(julianday(:as_of) - julianday(m.due_date) AS INTEGER)) AS max_days_overdue "
    "FROM lc_milestones m JOIN purchase_orders po ON po.id = m.po_id "
    "JOIN buyers b ON b.id = po.buyer_id "
    "WHERE m.status IN ('pending','due','overdue') AND m.due_date < :as_of "
    "GROUP BY b.code ORDER BY overdue_cents DESC LIMIT :limit",
    "penalty-waiver-rate-by-buyer | Waived share of penalty accruals by buyer | SELECT "
    "b.code AS buyer, COUNT(pa.id) AS accruals, SUM(pa.amount_cents) AS accrued_cents, "
    "SUM(CASE WHEN pa.status = 'waived' THEN pa.amount_cents ELSE 0 END) AS waived_cents, "
    "ROUND(SUM(CASE WHEN pa.status = 'waived' THEN pa.amount_cents ELSE 0 END) * 100.0 "
    "/ NULLIF(SUM(pa.amount_cents), 0), 2) AS waived_pct, MAX(pa.days_late) AS max_days_late "
    "FROM penalty_accruals pa JOIN purchase_orders po ON po.id = pa.po_id "
    "JOIN buyers b ON b.id = po.buyer_id GROUP BY b.code "
    "ORDER BY accrued_cents DESC LIMIT :limit",
    "tna-owner-completion | TNA task completion and overdue load by owner | SELECT "
    "CASE WHEN owner = '' THEN 'unassigned' ELSE owner END AS owner, "
    "COUNT(*) AS tasks, SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done_tasks, "
    "ROUND(SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) * 100.0 "
    "/ NULLIF(COUNT(*), 0), 2) AS done_pct, "
    "SUM(CASE WHEN status != 'done' AND planned_date < :as_of THEN 1 ELSE 0 END) "
    "AS overdue_tasks, MIN(CASE WHEN status != 'done' THEN planned_date END) "
    "AS earliest_open_planned FROM tna_tasks GROUP BY owner "
    "ORDER BY overdue_tasks DESC, tasks DESC LIMIT :limit",
)
