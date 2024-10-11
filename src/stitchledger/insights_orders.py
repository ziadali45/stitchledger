"""Order, fabric, cutting, sewing and quality reports.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
adding a report is adding a row here, not copying a handler.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ORDERS_REPORTS: tuple[Report, ...] = reports(
    "orders-by-status | Purchase orders and value by status | SELECT status, COUNT(*) AS "
    "orders, SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents FROM "
    "purchase_orders GROUP BY status ORDER BY status",
    "buyer-order-book | Open order value by buyer | SELECT b.code AS buyer, COUNT(po.id) AS "
    "orders, SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id WHERE po.status IN "
    "('confirmed','in_production') GROUP BY b.code ORDER BY value_cents DESC LIMIT :limit",
    "shipments-due | Open orders by ship date from as-of | SELECT code AS po, ship_date, "
    "quantity, status, CAST(julianday(ship_date) - julianday(:as_of) AS INTEGER) AS "
    "days_to_ship FROM purchase_orders WHERE status IN ('confirmed','in_production') ORDER BY "
    "ship_date LIMIT :limit",
    "fabric-position | Inspected and free metres by fabric and colour | SELECT fabric_code, "
    "colour, COUNT(*) AS rolls, SUM(CAST(inspected_m AS REAL)) AS inspected_m, "
    "SUM(CAST(length_m AS REAL)) AS length_m FROM fabric_rolls WHERE status != 'rejected' GROUP "
    "BY fabric_code, colour ORDER BY fabric_code, colour LIMIT :limit",
    "rolls-awaiting-inspection | Received rolls not yet inspected | SELECT code, fabric_code, "
    "colour, length_m, received_date FROM fabric_rolls WHERE status = 'received' ORDER BY "
    "received_date, code LIMIT :limit",
    "reservations-held | Held fabric reservations by order | SELECT po.code AS po, COUNT(*) AS "
    "reservations, SUM(CAST(r.metres AS REAL)) AS held_m FROM reservations r JOIN "
    "purchase_orders po ON po.id = r.po_id WHERE r.status = 'held' GROUP BY po.code ORDER BY "
    "held_m DESC LIMIT :limit",
    "trim-low-stock | Trim lines at or below a quantity threshold | SELECT code, item_code, "
    "quantity, unit, status FROM trim_stock WHERE status != 'exhausted' ORDER BY quantity, code "
    "LIMIT :limit",
    "cutting-progress | Planned versus bundled pieces by order | SELECT po.code AS po, "
    "SUM(cp.planned_qty) AS planned, COALESCE(SUM(b.quantity), 0) AS bundled FROM cut_plans cp "
    "JOIN purchase_orders po ON po.id = cp.po_id LEFT JOIN bundles b ON b.cut_plan_id = cp.id "
    "WHERE cp.status != 'cancelled' GROUP BY po.code ORDER BY po.code LIMIT :limit",
    "wip-by-stage | Bundle pieces waiting at each stage | SELECT stage, COUNT(*) AS bundles, "
    "SUM(quantity) AS pieces FROM bundles WHERE status IN ('open','rework','complete') GROUP BY "
    "stage ORDER BY pieces DESC",
    "line-output | Produced and defects by sewing line, recent first | SELECT sl.code AS line, "
    "pe.entry_date, SUM(pe.produced) AS produced, SUM(pe.defects) AS defects FROM "
    "production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id GROUP BY sl.code, "
    "pe.entry_date ORDER BY pe.entry_date DESC, sl.code LIMIT :limit",
    "dhu-by-line | Defects per hundred units by line | SELECT sl.code AS line, SUM(pe.produced) "
    "AS produced, SUM(pe.defects) AS defects, ROUND(SUM(pe.defects) * 100.0 / "
    "NULLIF(SUM(pe.produced), 0), 2) AS dhu FROM production_entries pe JOIN sewing_lines sl ON "
    "sl.id = pe.line_id GROUP BY sl.code ORDER BY dhu DESC LIMIT :limit",
    "operator-skill-mix | Operators by skill grade and line | SELECT sl.code AS line, "
    "lo.skill_grade, COUNT(*) AS operators, ROUND(AVG(lo.efficiency_bp) / 100.0, 1) AS "
    "avg_efficiency_pct FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id WHERE "
    "lo.status = 'active' GROUP BY sl.code, lo.skill_grade ORDER BY sl.code, lo.skill_grade "
    "LIMIT :limit",
    "inspection-results | Inspection outcomes by kind | SELECT kind, result, COUNT(*) AS "
    "inspections, SUM(defects_found) AS defects FROM inspections GROUP BY kind, result ORDER BY "
    "kind, result",
    "defect-pareto | Defect counts by code across inspections | SELECT defect_code, category, "
    "SUM(count) AS total FROM defect_records GROUP BY defect_code, category ORDER BY total DESC "
    "LIMIT :limit",
    "rework-open | Open rework orders oldest first | SELECT code, defect_code, quantity, "
    "status, opened_date, CAST(julianday(:as_of) - julianday(opened_date) AS INTEGER) AS "
    "age_days FROM rework_orders WHERE status IN ('open','in_progress') ORDER BY opened_date "
    "LIMIT :limit",
    "packed-by-order | Packed carton pieces by order | SELECT po.code AS po, COUNT(*) AS "
    "cartons, SUM(c.quantity) AS pieces, SUM(CAST(c.gross_weight_kg AS REAL)) AS gross_kg FROM "
    "cartons c JOIN purchase_orders po ON po.id = c.po_id WHERE c.status != 'held' GROUP BY "
    "po.code ORDER BY po.code LIMIT :limit",
    "shipment-schedule | Booked and moving shipments | SELECT s.code AS shipment, po.code AS "
    "po, s.ship_date, s.method, s.quantity, s.status FROM shipments s JOIN purchase_orders po "
    "ON po.id = s.po_id WHERE s.status IN ('booked','loaded','in_transit') ORDER BY s.ship_date "
    "LIMIT :limit",
    "invoice-ageing | Outstanding invoices by due bucket | SELECT CASE WHEN julianday(:as_of) - "
    "julianday(due_date) <= 0 THEN 'current' WHEN julianday(:as_of) - julianday(due_date) <= 30 "
    "THEN '1_30' WHEN julianday(:as_of) - julianday(due_date) <= 60 THEN '31_60' ELSE 'over_60' "
    "END AS bucket, COUNT(*) AS invoices, SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices WHERE status IN ('issued','part_paid','overdue') GROUP BY bucket ORDER BY "
    "bucket",
    "certificates-expiring | Certificates expiring within 90 days of as-of | SELECT code, kind, "
    "issuer, expiry_date, status, CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER) "
    "AS days_left FROM certificates WHERE status IN ('valid','expiring') AND "
    "julianday(expiry_date) - julianday(:as_of) <= 90 ORDER BY expiry_date LIMIT :limit",
    "tna-overdue | Pending TNA tasks past planned date | SELECT po.code AS po, t.name AS task, "
    "t.owner, t.planned_date, t.status, CAST(julianday(:as_of) - julianday(t.planned_date) AS "
    "INTEGER) AS days_overdue FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id WHERE "
    "t.status IN ('pending','blocked') AND t.planned_date < :as_of ORDER BY t.planned_date "
    "LIMIT :limit",
    "audit-findings-open | Open compliance findings by severity | SELECT severity, category, "
    "COUNT(*) AS findings FROM audit_findings WHERE status != 'closed' GROUP BY severity, "
    "category ORDER BY severity, category",
    "samples-by-stage | Samples by kind and status with average round | SELECT kind, status, "
    "COUNT(*) AS samples, ROUND(AVG(round_no), 2) AS avg_round, MAX(round_no) AS max_round FROM "
    "samples GROUP BY kind, status ORDER BY kind, status LIMIT :limit",
    "overdue-samples | Sent samples past their buyer decision due date | SELECT s.code AS "
    "sample, st.code AS style, s.kind, s.round_no, s.sent_date, s.due_date, "
    "CAST(julianday(:as_of) - julianday(s.due_date) AS INTEGER) AS days_overdue FROM samples s "
    "JOIN styles st ON st.id = s.style_id WHERE s.status = 'sent' AND s.due_date < :as_of ORDER "
    "BY s.due_date, s.code LIMIT :limit",
    "fit-comments-open | Unverified fit comments by severity and area | SELECT severity, area, "
    "COUNT(*) AS comments, SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS still_open FROM "
    "fit_comments WHERE status != 'verified' GROUP BY severity, area ORDER BY severity, area "
    "LIMIT :limit",
    "sample-decision-times | Average days to sample decision by stage | SELECT kind, COUNT(*) "
    "AS decided, ROUND(AVG(julianday(decision_date) - julianday(sent_date)), 1) AS avg_days, "
    "MAX(CAST(julianday(decision_date) - julianday(sent_date) AS INTEGER)) AS slowest_days FROM "
    "samples WHERE decision_date IS NOT NULL GROUP BY kind ORDER BY kind LIMIT :limit",
    "fit-comments-by-severity | Fit comments by severity and status | SELECT severity, status, "
    "COUNT(*) AS comments FROM fit_comments GROUP BY severity, status ORDER BY severity, status "
    "LIMIT :limit",
    "bookings-by-method | Active shipment bookings by transport method | SELECT method, "
    "COUNT(*) AS bookings, SUM(CAST(julianday(eta) - julianday(etd) AS INTEGER)) AS "
    "transit_days FROM shipment_bookings WHERE status NOT IN ('arrived','cancelled') GROUP BY "
    "method ORDER BY method LIMIT :limit",
    "wash-quantity-by-process | Washed pieces and batches by process | SELECT r.process, "
    "COUNT(*) AS batches, SUM(b.quantity) AS pieces, SUM(CASE WHEN b.result = 'pass' THEN 1 "
    "ELSE 0 END) AS passed FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id GROUP "
    "BY r.process ORDER BY r.process LIMIT :limit",
    "certifications-expiring | Active certifications by expiry date | SELECT code, "
    "operator_code, skill, level, expiry_date, CAST(julianday(expiry_date) - julianday(:as_of) "
    "AS INTEGER) AS days_left FROM operator_certifications WHERE status = 'active' ORDER BY "
    "expiry_date LIMIT :limit",
    "certifications-by-skill | Certifications by skill and level | SELECT skill, level, "
    "COUNT(*) AS certifications, COUNT(DISTINCT operator_code) AS operators FROM "
    "operator_certifications WHERE status = 'active' GROUP BY skill, level ORDER BY skill, "
    "level LIMIT :limit",
    "amendments-by-kind | Order amendments by kind and status | SELECT kind, status, COUNT(*) "
    "AS amendments FROM order_amendments GROUP BY kind, status ORDER BY kind, status LIMIT "
    ":limit",
    "bookings-by-status | Shipment bookings by status and method | SELECT status, method, "
    "COUNT(*) AS bookings FROM shipment_bookings GROUP BY status, method ORDER BY status, "
    "method LIMIT :limit",
    "fit-comments-by-area | Fit comments by garment area and severity | SELECT area, severity, "
    "COUNT(*) AS comments, SUM(CASE WHEN status != 'verified' THEN 1 ELSE 0 END) AS unverified "
    "FROM fit_comments GROUP BY area, severity ORDER BY unverified DESC, area LIMIT :limit",
    "machines-by-kind | Active machines by kind and line | SELECT m.kind, COALESCE(l.code, "
    "'unassigned') AS line, COUNT(*) AS machines FROM machines m LEFT JOIN sewing_lines l ON "
    "l.id = m.line_id WHERE m.status = 'active' GROUP BY m.kind, line ORDER BY m.kind, line "
    "LIMIT :limit",
    "amendments-open | Open order amendments by order and kind | SELECT po.code AS po, a.code, "
    "a.kind, a.status, a.new_quantity, a.new_price_cents, a.new_ship_date FROM order_amendments "
    "a JOIN purchase_orders po ON po.id = a.po_id WHERE a.status IN ('proposed','approved') "
    "ORDER BY po.code, a.id LIMIT :limit",
    "maintenance-overdue | Open maintenance jobs past their scheduled date | SELECT j.code, "
    "m.code AS machine, j.kind, j.scheduled_date, j.status, CAST(julianday(:as_of) - "
    "julianday(j.scheduled_date) AS INTEGER) AS days_overdue FROM maintenance_jobs j JOIN "
    "machines m ON m.id = j.machine_id WHERE j.status IN ('scheduled','in_progress') AND "
    "j.scheduled_date < :as_of ORDER BY j.scheduled_date LIMIT :limit",
    "remaining-work-by-order | Unproduced pieces and SMV minutes by open order | SELECT "
    "po.code AS po, b.code AS buyer, po.ship_date, po.quantity, "
    "COALESCE(SUM(pe.produced), 0) AS produced, "
    "po.quantity - COALESCE(SUM(pe.produced), 0) AS remaining_pieces, "
    "ROUND((po.quantity - COALESCE(SUM(pe.produced), 0)) * CAST(s.smv_minutes AS REAL), 2) "
    "AS remaining_minutes, CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS "
    "days_to_ship FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id JOIN styles s "
    "ON s.id = po.style_id LEFT JOIN production_entries pe ON pe.po_id = po.id WHERE "
    "po.status IN ('confirmed','in_production') GROUP BY po.id ORDER BY po.ship_date, po.code "
    "LIMIT :limit",
    "line-capacity-book | Staffed minutes per sewing line | SELECT code AS line, operators, "
    "shift_minutes, operators * shift_minutes AS staffed_minutes, status FROM sewing_lines "
    "ORDER BY status, code LIMIT :limit",
    "production-recent-days | Produced and defects per day, last fourteen days | SELECT "
    "entry_date, SUM(produced) AS produced, SUM(defects) AS defects, "
    "COUNT(DISTINCT line_id) AS lines_reporting FROM production_entries WHERE entry_date > "
    "date(:as_of, '-14 days') AND entry_date <= :as_of GROUP BY entry_date ORDER BY "
    "entry_date DESC LIMIT :limit",
    "inspection-outcomes-by-buyer | Closed final lots accepted and rejected by buyer | "
    "SELECT b.code AS buyer, COUNT(*) AS lots, "
    "SUM(CASE WHEN i.result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
    "SUM(CASE WHEN i.result = 'reject' THEN 1 ELSE 0 END) AS rejected, "
    "ROUND(SUM(CASE WHEN i.result = 'reject' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) "
    "AS reject_pct FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
    "JOIN buyers b ON b.id = po.buyer_id WHERE i.kind IN ('final','pre_shipment') "
    "AND i.status = 'closed' GROUP BY b.code ORDER BY reject_pct DESC, b.code LIMIT :limit",
    "final-inspection-monthly | Final lot outcomes by inspected month | SELECT "
    "substr(i.inspected_date, 1, 7) AS month, COUNT(*) AS lots, "
    "SUM(CASE WHEN i.result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
    "SUM(i.defects_found) AS defects, SUM(i.sample_size) AS sampled FROM inspections i "
    "WHERE i.kind IN ('final','pre_shipment') AND i.status = 'closed' "
    "GROUP BY month ORDER BY month DESC LIMIT :limit",
    "open-inspections-ageing | Open inspections with days since the order ship date | "
    "SELECT i.code, po.code AS po, i.kind, i.lot_size, i.sample_size, po.ship_date, "
    "CAST(julianday(:as_of) - julianday(po.ship_date) AS INTEGER) AS days_past_ship "
    "FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
    "WHERE i.status = 'open' ORDER BY po.ship_date, i.code LIMIT :limit",
    "packing-progress-by-order | Packed pieces versus ordered quantity by order | SELECT "
    "po.code AS po, po.quantity AS ordered, COALESCE(SUM(c.quantity), 0) AS packed, "
    "COUNT(c.id) AS cartons, ROUND(COALESCE(SUM(c.quantity), 0) * 100.0 / po.quantity, 2) "
    "AS packed_pct FROM purchase_orders po LEFT JOIN cartons c ON c.po_id = po.id "
    "AND c.status != 'held' WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY po.id ORDER BY packed_pct, po.code LIMIT :limit",
    "carton-weight-outliers | Cartons over 25kg or with no declared weight | SELECT c.code, "
    "po.code AS po, c.quantity, c.gross_weight_kg, c.status FROM cartons c "
    "JOIN purchase_orders po ON po.id = c.po_id WHERE c.status != 'held' AND "
    "(c.gross_weight_kg IS NULL OR CAST(c.gross_weight_kg AS REAL) = 0 "
    "OR CAST(c.gross_weight_kg AS REAL) > 25) ORDER BY c.code LIMIT :limit",
    "carton-fill-by-colour | Cartons and average pieces per carton by colour | SELECT colour, "
    "COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "ROUND(SUM(quantity) * 1.0 / COUNT(*), 2) AS pieces_per_carton, "
    "ROUND(SUM(CAST(gross_weight_kg AS REAL)), 3) AS gross_kg FROM cartons "
    "WHERE status != 'held' GROUP BY colour ORDER BY colour LIMIT :limit",
    "findings-by-category-severity | Audit findings by category and severity | SELECT "
    "category, severity, COUNT(*) AS findings, "
    "SUM(CASE WHEN status != 'closed' THEN 1 ELSE 0 END) AS open_findings "
    "FROM audit_findings GROUP BY category, severity "
    "ORDER BY category, severity LIMIT :limit",
    "capa-open-by-owner | Open CAPA actions and overdue count by owner | SELECT "
    "COALESCE(c.owner, 'unassigned') AS owner, COUNT(*) AS open_actions, "
    "SUM(CASE WHEN c.due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "MIN(c.due_date) AS earliest_due FROM capa_actions c "
    "WHERE c.status NOT IN ('done','verified') GROUP BY owner "
    "ORDER BY overdue DESC, open_actions DESC, owner LIMIT :limit",
    "audit-findings-by-buyer | Findings and open CAPA actions by buyer | SELECT "
    "COALESCE(b.code, 'factory') AS buyer, COUNT(DISTINCT f.id) AS findings, "
    "COUNT(DISTINCT CASE WHEN f.severity = 'critical' AND f.status != 'closed' "
    "THEN f.id END) AS open_critical, COUNT(c.id) AS capa_actions, "
    "SUM(CASE WHEN c.status NOT IN ('done','verified') THEN 1 ELSE 0 END) AS open_actions "
    "FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id "
    "LEFT JOIN capa_actions c ON c.finding_id = f.id GROUP BY buyer "
    "ORDER BY open_critical DESC, findings DESC, buyer LIMIT :limit",
    "free-metres-by-lot | Inspected, held and free metres by shade lot | SELECT "
    "fr.fabric_code, fr.colour, fr.shade_lot, COUNT(*) AS rolls, "
    "ROUND(SUM(CAST(fr.inspected_m AS REAL)), 3) AS inspected_m, "
    "ROUND(COALESCE(SUM(held.metres), 0), 3) AS held_m, "
    "ROUND(SUM(CAST(fr.inspected_m AS REAL)) - COALESCE(SUM(held.metres), 0), 3) AS free_m "
    "FROM fabric_rolls fr LEFT JOIN (SELECT roll_id, SUM(CAST(metres AS REAL)) AS metres "
    "FROM reservations WHERE status IN ('held','issued') GROUP BY roll_id) held "
    "ON held.roll_id = fr.id WHERE fr.status IN ('inspected','reserved') "
    "GROUP BY fr.fabric_code, fr.colour, fr.shade_lot "
    "ORDER BY fr.fabric_code, fr.colour, fr.shade_lot LIMIT :limit",
    "held-metres-by-order-lot | Held reservation metres by order and shade lot | SELECT "
    "po.code AS po, fr.shade_lot, COUNT(*) AS reservations, "
    "ROUND(SUM(CAST(r.metres AS REAL)), 3) AS held_m FROM reservations r "
    "JOIN purchase_orders po ON po.id = r.po_id "
    "JOIN fabric_rolls fr ON fr.id = r.roll_id WHERE r.status = 'held' "
    "GROUP BY po.id, fr.shade_lot ORDER BY po.code, held_m DESC LIMIT :limit",
    "rolls-received-recently | Rolls received in the last seven days by fabric | SELECT "
    "fabric_code, colour, COUNT(*) AS rolls, "
    "ROUND(SUM(CAST(length_m AS REAL)), 3) AS metres, MAX(received_date) AS latest_received "
    "FROM fabric_rolls WHERE received_date > date(:as_of, '-7 days') "
    "AND received_date <= :as_of GROUP BY fabric_code, colour "
    "ORDER BY fabric_code, colour LIMIT :limit",
    "operators-by-grade-line | Active operators by line, grade and status | SELECT "
    "l.code AS line, lo.skill_grade, lo.status, COUNT(*) AS operators, "
    "ROUND(AVG(lo.efficiency_bp), 0) AS avg_efficiency_bp FROM line_operators lo "
    "JOIN sewing_lines l ON l.id = lo.line_id "
    "GROUP BY l.id, lo.skill_grade, lo.status ORDER BY l.code, lo.skill_grade, lo.status "
    "LIMIT :limit",
    "attendance-by-line-month | Recorded attendance and output by line and month | SELECT "
    "l.code AS line, substr(pe.entry_date, 1, 7) AS month, COUNT(*) AS entry_hours, "
    "ROUND(AVG(pe.operators_present), 2) AS avg_present, l.operators AS staffed, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects "
    "FROM production_entries pe JOIN sewing_lines l ON l.id = pe.line_id "
    "GROUP BY l.id, month ORDER BY month DESC, l.code LIMIT :limit",
    "skill-coverage-by-skill | Certified operators and expiry horizon by skill | SELECT "
    "skill, COUNT(DISTINCT operator_code) AS operators, "
    "COUNT(DISTINCT CASE WHEN level = 'advanced' THEN operator_code END) AS advanced, "
    "SUM(CASE WHEN expiry_date <= date(:as_of, '+90 days') THEN 1 ELSE 0 END) AS expiring_soon "
    "FROM operator_certifications WHERE status = 'active' AND expiry_date >= :as_of "
    "GROUP BY skill ORDER BY operators, skill LIMIT :limit",
    "peak-interval-by-meter-month | Largest consumption interval by meter and month | SELECT "
    "m.code AS meter, m.kind, substr(r.reading_date, 1, 7) AS month, COUNT(*) AS readings, "
    "ROUND(SUM(CAST(r.consumption AS REAL)), 3) AS consumption, "
    "ROUND(MAX(CAST(r.consumption AS REAL)), 3) AS peak_interval, "
    "SUM(r.cost_cents) AS cost_cents FROM meter_readings r "
    "JOIN utility_meters m ON m.id = r.meter_id "
    "WHERE r.status = 'recorded' AND CAST(r.consumption AS REAL) > 0 "
    "GROUP BY m.id, month ORDER BY month DESC, peak_interval DESC LIMIT :limit",
    "wash-chemical-by-recipe | Liquor and chemical load by wash recipe | SELECT "
    "wr.code AS recipe, wr.process, COUNT(wb.id) AS batches, "
    "ROUND(SUM(CAST(wb.garment_weight_kg AS REAL)), 3) AS garment_kg, "
    "ROUND(SUM(CAST(wb.garment_weight_kg AS REAL) * CAST(wr.liquor_ratio AS REAL)), 3) "
    "AS liquor_litres, "
    "ROUND(SUM(CAST(wb.garment_weight_kg AS REAL) * CAST(wr.liquor_ratio AS REAL) "
    "* CAST(wr.dose_g_per_litre AS REAL)) / 1000, 3) AS chemical_kg "
    "FROM wash_batches wb JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status IN ('done','failed') GROUP BY wr.id "
    "ORDER BY chemical_kg DESC, wr.code LIMIT :limit",
    "wash-shrinkage-by-recipe | Average shrinkage against target by wash recipe | SELECT "
    "wr.code AS recipe, wr.target_shrinkage_bp, COUNT(wb.id) AS done_batches, "
    "ROUND(AVG(wb.shrinkage_bp), 0) AS avg_shrinkage_bp, "
    "ROUND(AVG(wb.shrinkage_bp) - wr.target_shrinkage_bp, 0) AS drift_bp, "
    "SUM(CASE WHEN wb.result = 'fail' THEN 1 ELSE 0 END) AS failed_results "
    "FROM wash_batches wb JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status = 'done' GROUP BY wr.id ORDER BY drift_bp DESC, wr.code LIMIT :limit",
    "downtime-by-machine-month | Breakdown downtime by machine and month | SELECT "
    "m.code AS machine, m.kind, substr(j.completed_date, 1, 7) AS month, "
    "COUNT(j.id) AS breakdowns, SUM(j.downtime_minutes) AS downtime_minutes, "
    "ROUND(SUM(j.downtime_minutes) / 60.0, 2) AS downtime_hours, "
    "SUM(j.cost_cents) AS cost_cents FROM maintenance_jobs j "
    "JOIN machines m ON m.id = j.machine_id "
    "WHERE j.status = 'done' AND j.kind = 'breakdown' "
    "GROUP BY m.id, month ORDER BY month DESC, downtime_minutes DESC, m.code LIMIT :limit",
    "maintenance-backlog-by-kind | Open maintenance backlog ageing by job kind | SELECT "
    "kind, COUNT(*) AS open_jobs, "
    "SUM(CASE WHEN scheduled_date < :as_of THEN 1 ELSE 0 END) AS overdue_jobs, "
    "MIN(scheduled_date) AS oldest_scheduled, "
    "ROUND(AVG(julianday(:as_of) - julianday(scheduled_date)), 1) AS avg_age_days "
    "FROM maintenance_jobs WHERE status IN ('scheduled','in_progress') "
    "GROUP BY kind ORDER BY kind LIMIT :limit",
    "machines-by-age-band | Active machines by installed-age band | SELECT "
    "CASE WHEN (julianday(:as_of) - julianday(installed_date)) / 365.25 < 2 "
    "THEN 'under_2_years' "
    "WHEN (julianday(:as_of) - julianday(installed_date)) / 365.25 < 5 "
    "THEN '2_to_5_years' "
    "WHEN (julianday(:as_of) - julianday(installed_date)) / 365.25 < 10 "
    "THEN '5_to_10_years' ELSE '10_plus_years' END AS age_band, "
    "COUNT(*) AS machines, MIN(installed_date) AS oldest_installed, "
    "MAX(installed_date) AS newest_installed FROM machines WHERE status = 'active' "
    "GROUP BY age_band "
    "ORDER BY MIN(julianday(:as_of) - julianday(installed_date)) LIMIT :limit",
    "defect-trend-by-category-month | Defects and severity weight by category and month | "
    "SELECT d.category, substr(COALESCE(i.inspected_date, substr(i.created_at, 1, 10)), 1, 7) "
    "AS month, SUM(d.count) AS defects, "
    "SUM(d.count * CASE d.severity WHEN 'critical' THEN 5 WHEN 'major' THEN 2 ELSE 1 END) "
    "AS weighted_defects, "
    "SUM(CASE WHEN d.severity = 'critical' THEN d.count ELSE 0 END) AS critical_defects "
    "FROM defect_records d JOIN inspections i ON i.id = d.inspection_id "
    "GROUP BY d.category, month ORDER BY month DESC, defects DESC, d.category LIMIT :limit",
    "inspector-density-by-month | Inspector accept rate and defect density by month | "
    "SELECT COALESCE(NULLIF(inspector, ''), 'unrecorded') AS inspector, "
    "substr(inspected_date, 1, 7) AS month, COUNT(*) AS lots, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
    "ROUND(SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) "
    "AS accept_rate_pct, SUM(sample_size) AS sampled, SUM(defects_found) AS defects, "
    "ROUND(SUM(defects_found) * 100.0 / SUM(sample_size), 2) AS defects_per_hundred "
    "FROM inspections WHERE status = 'closed' AND inspected_date IS NOT NULL "
    "GROUP BY inspector, month ORDER BY month DESC, inspector LIMIT :limit",
    "rework-queue-by-defect-age | Open rework pieces by defect code and age bucket | "
    "SELECT defect_code, "
    "CASE WHEN julianday(:as_of) - julianday(opened_date) <= 7 THEN '0_7_days' "
    "WHEN julianday(:as_of) - julianday(opened_date) <= 14 THEN '8_14_days' "
    "WHEN julianday(:as_of) - julianday(opened_date) <= 30 THEN '15_30_days' "
    "ELSE 'over_30_days' END AS age_bucket, "
    "COUNT(*) AS orders, SUM(quantity) AS pieces, MIN(opened_date) AS oldest_opened "
    "FROM rework_orders WHERE status IN ('open','in_progress') "
    "GROUP BY defect_code, age_bucket "
    "ORDER BY defect_code, MIN(julianday(:as_of) - julianday(opened_date)) LIMIT :limit",
)
