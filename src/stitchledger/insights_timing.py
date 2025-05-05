"""Timing reports: due months, rates, spreads and calendar buckets.

Declared SQL rows over the shared runner; money stays integer
cents and decimal aggregates use the exact dec_* functions.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

TIMING_REPORTS: tuple[Report, ...] = reports(
    "invoice-due-month-outstanding | Outstanding invoice value by due month | SELECT "
    "substr(due_date, 1, 7) AS due_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS billed_cents, SUM(paid_cents) AS paid_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices WHERE status != 'void' AND paid_cents < amount_cents "
    "GROUP BY due_month ORDER BY due_month",
    "inspection-defect-rate-by-kind | Defects per sampled piece by inspection kind | SELECT "
    "kind, COUNT(*) AS inspections, SUM(sample_size) AS sampled, "
    "SUM(defects_found) AS defects, "
    "SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected "
    "FROM inspections GROUP BY kind ORDER BY defects DESC, kind",
    "rework-repeat-bundles-by-defect | Bundles reworked more than once by defect | SELECT "
    "defect_code, COUNT(*) AS rework_orders, COUNT(DISTINCT bundle_id) AS bundles, "
    "SUM(quantity) AS pieces FROM rework_orders "
    "GROUP BY defect_code HAVING COUNT(*) > COUNT(DISTINCT bundle_id) "
    "ORDER BY rework_orders DESC, defect_code",
    "carton-density-by-colour | Carton pieces and gross weight by colour | SELECT "
    "colour, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 2) AS gross_kg "
    "FROM cartons GROUP BY colour ORDER BY pieces DESC, colour",
    "shipment-quantity-by-method-status | Shipment quantity by method and status | SELECT "
    "method, status, COUNT(*) AS shipments, SUM(quantity) AS pieces "
    "FROM shipments GROUP BY method, status ORDER BY pieces DESC, method",
    "bundle-open-age-by-stage | Open bundle age in days by stage | SELECT "
    "stage, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "ROUND(AVG(julianday(:as_of) - julianday(date(created_at))), 1) AS avg_age_days, "
    "MAX(CAST(julianday(:as_of) - julianday(date(created_at)) AS INTEGER)) AS oldest_days "
    "FROM bundles WHERE status = 'open' GROUP BY stage ORDER BY oldest_days DESC, stage",
    "cut-plan-planned-share-of-order | Planned cut quantity against order quantity | SELECT "
    "po.code AS po, COUNT(cp.id) AS cut_plans, SUM(cp.planned_qty) AS planned_qty, "
    "po.quantity AS order_qty FROM cut_plans cp "
    "JOIN purchase_orders po ON po.id = cp.po_id "
    "GROUP BY po.code, po.quantity ORDER BY planned_qty DESC, po",
    "operator-grade-mix-by-line | Active operators by line and skill grade | SELECT "
    "sl.code AS line, lo.skill_grade, COUNT(*) AS operators, "
    "CAST(AVG(lo.efficiency_bp) AS INTEGER) AS avg_efficiency_bp "
    "FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id "
    "WHERE lo.status = 'active' GROUP BY sl.code, lo.skill_grade "
    "ORDER BY line, lo.skill_grade",
    "style-category-sold-value | Order value and pieces by style category | SELECT "
    "s.category, COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category ORDER BY value_cents DESC, s.category",
    "fabric-roll-gsm-spread-by-fabric | GSM range across rolls by fabric | SELECT "
    "fabric_code, COUNT(*) AS rolls, MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm, "
    "MAX(gsm) - MIN(gsm) AS gsm_spread, dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted') "
    "GROUP BY fabric_code ORDER BY gsm_spread DESC, fabric_code",
    "trim-zero-stock-items | Trim items at zero quantity by unit | SELECT "
    "unit, COUNT(*) AS items, SUM(unit_cost_cents) AS unit_cost_cents "
    "FROM trim_stock WHERE quantity = 0 AND status != 'exhausted' "
    "GROUP BY unit ORDER BY items DESC, unit",
    "sample-overdue-days-by-kind | Undecided samples past due by kind | SELECT "
    "kind, COUNT(*) AS samples, "
    "SUM(CASE WHEN due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "MAX(CAST(julianday(:as_of) - julianday(due_date) AS INTEGER)) AS worst_overdue_days "
    "FROM samples WHERE decision_date = '' "
    "GROUP BY kind ORDER BY overdue DESC, kind",
    "production-hour-band-output | Produced and defects by shift hour band | SELECT "
    "CASE WHEN hour < 10 THEN 'early' WHEN hour < 14 THEN 'midday' "
    "WHEN hour < 18 THEN 'afternoon' ELSE 'evening' END AS hour_band, "
    "COUNT(*) AS entries, SUM(produced) AS produced, SUM(defects) AS defects "
    "FROM production_entries GROUP BY hour_band ORDER BY produced DESC",
    "defect-count-by-inspector | Recorded defects by inspector and severity | SELECT "
    "i.inspector, d.severity, COUNT(DISTINCT i.id) AS inspections, "
    "SUM(d.count) AS defects FROM defect_records d "
    "JOIN inspections i ON i.id = d.inspection_id "
    "GROUP BY i.inspector, d.severity ORDER BY defects DESC, i.inspector",
    "maintenance-interval-by-kind | Maintenance jobs and downtime by kind | SELECT "
    "kind, COUNT(*) AS jobs, "
    "SUM(CASE WHEN completed_date != '' THEN 1 ELSE 0 END) AS completed, "
    "SUM(downtime_minutes) AS downtime_minutes, SUM(cost_cents) AS cost_cents "
    "FROM maintenance_jobs GROUP BY kind ORDER BY downtime_minutes DESC, kind",
    "meter-reading-span-by-meter | Meter readings span and consumption by meter | SELECT "
    "um.code AS meter, um.kind, COUNT(mr.id) AS readings, "
    "MIN(mr.reading_date) AS first_reading, MAX(mr.reading_date) AS last_reading, "
    "dec_round(dec_sum(mr.consumption), 2) AS consumption, SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.code, um.kind ORDER BY cost_cents DESC, meter",
    "wash-batch-weight-by-recipe | Wash batches and garment weight by recipe | SELECT "
    "wr.code AS recipe, COUNT(wb.id) AS batches, SUM(wb.quantity) AS pieces, "
    "dec_round(dec_sum(wb.garment_weight_kg), 1) AS garment_kg, "
    "CAST(AVG(wb.shrinkage_bp) AS INTEGER) AS avg_shrinkage_bp "
    "FROM wash_recipes wr LEFT JOIN wash_batches wb ON wb.recipe_id = wr.id "
    "GROUP BY wr.code ORDER BY batches DESC, recipe",
    "label-serial-span-by-kind-status | Label batches and serial span by kind and status | SELECT "
    "kind, status, COUNT(*) AS batches, SUM(label_count) AS labels, "
    "MIN(start_serial) AS first_serial, MAX(start_serial + label_count - 1) AS last_serial "
    "FROM label_batches GROUP BY kind, status ORDER BY labels DESC, kind",
    "remnant-stock-by-fabric-status | Remnant metres by fabric and status | SELECT "
    "fr.fabric_code, r.status, COUNT(*) AS remnants, "
    "dec_round(dec_sum(r.metres), 1) AS metres "
    "FROM remnants r JOIN fabric_rolls fr ON fr.id = r.roll_id "
    "GROUP BY fr.fabric_code, r.status ORDER BY metres COLLATE DEC DESC, fr.fabric_code",
    "reservation-held-age-by-order | Held reservation age and metres by order | SELECT "
    "po.code AS po, COUNT(*) AS reservations, dec_round(dec_sum(r.metres), 1) AS held_m, "
    "MAX(CAST(julianday(:as_of) - julianday(date(r.created_at)) AS INTEGER)) AS oldest_days "
    "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
    "WHERE r.status = 'held' GROUP BY po.code ORDER BY oldest_days DESC, po",
    "certificate-matrix-by-kind-issuer | Certificates by kind and issuer | SELECT "
    "kind, issuer, COUNT(*) AS certificates, MIN(expiry_date) AS next_expiry, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY kind, issuer ORDER BY expired DESC, kind, issuer",
    "audit-finding-age-by-buyer-severity | Open findings age by buyer and severity | SELECT "
    "COALESCE(b.code, 'unassigned') AS buyer, f.severity, COUNT(*) AS findings, "
    "MAX(CAST(julianday(:as_of) - julianday(f.due_date) AS INTEGER)) AS worst_overdue_days "
    "FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id "
    "WHERE f.status = 'open' GROUP BY buyer, f.severity "
    "ORDER BY worst_overdue_days DESC, buyer",
    "capa-closure-rate-by-owner | CAPA actions closed share by owner | SELECT "
    "owner, COUNT(*) AS actions, "
    "SUM(CASE WHEN status IN ('done', 'verified') THEN 1 ELSE 0 END) AS closed, "
    "SUM(CASE WHEN status NOT IN ('done', 'verified') AND due_date < :as_of "
    "THEN 1 ELSE 0 END) AS overdue "
    "FROM capa_actions GROUP BY owner ORDER BY overdue DESC, owner",
    "fit-comment-backlog-by-round | Open fit comments by sample round and area | SELECT "
    "s.round_no, fc.area, COUNT(*) AS comments, "
    "SUM(CASE WHEN fc.status = 'open' THEN 1 ELSE 0 END) AS open_comments "
    "FROM fit_comments fc JOIN samples s ON s.id = fc.sample_id "
    "WHERE fc.status != 'verified' GROUP BY s.round_no, fc.area "
    "ORDER BY comments DESC, s.round_no",
    "orders-by-ship-week | Orders and pieces by ship week | SELECT "
    "strftime('%Y-W%W', ship_date) AS ship_week, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents "
    "FROM purchase_orders WHERE status NOT IN ('closed', 'cancelled') "
    "GROUP BY ship_week ORDER BY ship_week",
    "production-by-weekday | Production and defects by weekday | SELECT "
    "strftime('%w', entry_date) AS weekday, COUNT(DISTINCT entry_date) AS days, "
    "SUM(produced) AS produced, SUM(defects) AS defects "
    "FROM production_entries GROUP BY weekday ORDER BY weekday",
    "inspections-by-weekday | Inspections and defects by weekday | SELECT "
    "strftime('%w', inspected_date) AS weekday, COUNT(*) AS inspections, "
    "SUM(defects_found) AS defects, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted "
    "FROM inspections WHERE inspected_date != '' "
    "GROUP BY weekday ORDER BY weekday",
    "cartons-by-creation-month | Cartons packed by creation month | SELECT "
    "substr(created_at, 1, 7) AS created_month, COUNT(*) AS cartons, "
    "SUM(quantity) AS pieces, dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY created_month ORDER BY created_month DESC",
    "invoices-by-due-month | Invoices outstanding by due month | SELECT "
    "substr(due_date, 1, 7) AS due_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS billed_cents, SUM(paid_cents) AS paid_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices WHERE status != 'void' "
    "GROUP BY due_month ORDER BY due_month",
    "orders-by-season-month | Orders by ship month across seasons | SELECT "
    "substr(ship_date, 6, 2) AS ship_month, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces FROM purchase_orders "
    "GROUP BY ship_month ORDER BY ship_month",
    "rolls-by-receipt-week | Fabric rolls received by week | SELECT "
    "strftime('%Y-W%W', received_date) AS received_week, COUNT(*) AS rolls, "
    "dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE received_date != '' "
    "GROUP BY received_week ORDER BY received_week DESC",
    "trims-by-creation-month | Trim stock created by month | SELECT "
    "substr(created_at, 1, 7) AS created_month, COUNT(*) AS items, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY created_month ORDER BY created_month DESC",
    "samples-by-due-month | Samples due by month and status | SELECT "
    "substr(due_date, 1, 7) AS due_month, status, COUNT(*) AS samples "
    "FROM samples GROUP BY due_month, status ORDER BY due_month, status",
    "certificates-by-expiry-year | Certificates by expiry year | SELECT "
    "substr(expiry_date, 1, 4) AS expiry_year, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY expiry_year ORDER BY expiry_year",
    "maintenance-by-scheduled-week | Maintenance jobs by scheduled week | SELECT "
    "strftime('%Y-W%W', scheduled_date) AS scheduled_week, COUNT(*) AS jobs, "
    "SUM(downtime_minutes) AS downtime_minutes, SUM(cost_cents) AS cost_cents "
    "FROM maintenance_jobs GROUP BY scheduled_week ORDER BY scheduled_week DESC",
    "meter-readings-by-weekday | Meter readings and cost by weekday | SELECT "
    "strftime('%w', reading_date) AS weekday, COUNT(*) AS readings, "
    "dec_round(dec_sum(consumption), 2) AS consumption, SUM(cost_cents) AS cost_cents "
    "FROM meter_readings GROUP BY weekday ORDER BY weekday",
)
