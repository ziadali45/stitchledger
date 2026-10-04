"""Production, quality and stock reports split from order reports.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

PRODUCTION_REPORTS: tuple[Report, ...] = reports(
    "remaining-work-by-order | Unproduced pieces and SMV minutes by open order | SELECT "
    "po.code AS po, b.code AS buyer, po.ship_date, po.quantity, "
    "COALESCE(SUM(pe.produced), 0) AS produced, "
    "po.quantity - COALESCE(SUM(pe.produced), 0) AS remaining_pieces, "
    "dec_round(dec_mul(dec_sub(po.quantity, COALESCE(SUM(pe.produced), 0)), s.smv_minutes), 2) "
    "AS remaining_minutes, CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS "
    "days_to_ship FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id JOIN styles s "
    "ON s.id = po.style_id LEFT JOIN production_entries pe ON pe.po_id = po.id WHERE "
    "po.status IN ('confirmed','in_production') GROUP BY po.id ORDER BY po.ship_date, po.code ",
    "line-capacity-book | Staffed minutes per sewing line | SELECT code AS line, operators, "
    "shift_minutes, operators * shift_minutes AS staffed_minutes, status FROM sewing_lines "
    "ORDER BY status, code",
    "production-recent-days | Produced and defects per day, last fourteen days | SELECT "
    "entry_date, SUM(produced) AS produced, SUM(defects) AS defects, "
    "COUNT(DISTINCT line_id) AS lines_reporting FROM production_entries WHERE entry_date > "
    "date(:as_of, '-14 days') AND entry_date <= :as_of GROUP BY entry_date ORDER BY "
    "entry_date DESC",
    "inspection-outcomes-by-buyer | Closed final lots accepted and rejected by buyer | "
    "SELECT b.code AS buyer, COUNT(*) AS lots, "
    + rt.ACCEPTED_SUM
    + "SUM(CASE WHEN i.result = 'reject' THEN 1 ELSE 0 END) AS rejected, "
    + rt.pct("SUM(CASE WHEN i.result = 'reject' THEN 1 ELSE 0 END)", "COUNT(*)", "reject_pct")
    + "FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
    "JOIN buyers b ON b.id = po.buyer_id WHERE i.kind IN ('final','pre_shipment') "
    "AND i.status = 'closed' GROUP BY b.code ORDER BY reject_pct DESC, b.code",
    declared_sql(
        "final-inspection-monthly | Final lot outcomes by inspected month | SELECT "
        "substr(i.inspected_date, 1, 7) AS month, COUNT(*) AS lots, ",
        rt.ACCEPTED_SUM,
        "SUM(i.defects_found) AS defects, SUM(i.sample_size) AS sampled FROM inspections i "
        "WHERE i.kind IN ('final','pre_shipment') AND i.status = 'closed' "
        "GROUP BY month ORDER BY month DESC",
    ),
    "open-inspections-ageing | Open inspections with days since the order ship date | "
    "SELECT i.code, po.code AS po, i.kind, i.lot_size, i.sample_size, po.ship_date, "
    "CAST(julianday(:as_of) - julianday(po.ship_date) AS INTEGER) AS days_past_ship "
    + rt.INSPECTION_ORDER_FROM
    + "WHERE i.status = 'open' ORDER BY po.ship_date, i.code",
    "packing-progress-by-order | Packed pieces versus ordered quantity by order | SELECT "
    "po.code AS po, po.quantity AS ordered, COALESCE(SUM(c.quantity), 0) AS packed, "
    "COUNT(c.id) AS cartons, "
    + rt.pct("COALESCE(SUM(c.quantity), 0)", "po.quantity", "packed_pct")
    + "FROM purchase_orders po LEFT JOIN cartons c ON c.po_id = po.id "
    "AND c.status != 'held' WHERE po.status IN ('confirmed','in_production') "
    "GROUP BY po.id ORDER BY packed_pct, po.code",
    "carton-weight-outliers | Cartons over 25kg or with no declared weight | SELECT c.code, "
    "po.code AS po, c.quantity, c.gross_weight_kg, c.status FROM cartons c "
    "JOIN purchase_orders po ON po.id = c.po_id WHERE c.status != 'held' AND "
    "(c.gross_weight_kg IS NULL OR c.gross_weight_kg COLLATE DEC = '0' "
    "OR c.gross_weight_kg COLLATE DEC > '25') ORDER BY c.code",
    "carton-fill-by-colour | Cartons and average pieces per carton by colour | SELECT colour, "
    "COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_div(SUM(quantity), COUNT(*)), 2) AS pieces_per_carton, "
    "dec_round(dec_sum(gross_weight_kg), 3) AS gross_kg FROM cartons "
    "WHERE status != 'held' GROUP BY colour ORDER BY colour",
    "findings-by-category-severity | Audit findings by category and severity | SELECT "
    "category, severity, COUNT(*) AS findings, "
    "SUM(CASE WHEN status != 'closed' THEN 1 ELSE 0 END) AS open_findings "
    "FROM audit_findings GROUP BY category, severity "
    "ORDER BY category, severity",
    "capa-open-by-owner | Open CAPA actions and overdue count by owner | SELECT "
    "COALESCE(c.owner, 'unassigned') AS owner, COUNT(*) AS open_actions, "
    "SUM(CASE WHEN c.due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
    "MIN(c.due_date) AS earliest_due FROM capa_actions c "
    "WHERE c.status NOT IN ('done','verified') GROUP BY owner "
    "ORDER BY overdue DESC, open_actions DESC, owner",
    "audit-findings-by-buyer | Findings and open CAPA actions by buyer | SELECT "
    "COALESCE(b.code, 'factory') AS buyer, COUNT(DISTINCT f.id) AS findings, "
    "COUNT(DISTINCT CASE WHEN f.severity = 'critical' AND f.status != 'closed' "
    "THEN f.id END) AS open_critical, COUNT(c.id) AS capa_actions, "
    "SUM(CASE WHEN c.status NOT IN ('done','verified') THEN 1 ELSE 0 END) AS open_actions "
    "FROM audit_findings f LEFT JOIN buyers b ON b.id = f.buyer_id "
    "LEFT JOIN capa_actions c ON c.finding_id = f.id GROUP BY buyer "
    "ORDER BY open_critical DESC, findings DESC, buyer",
    "free-metres-by-lot | Inspected, held and free metres by shade lot | SELECT "
    "fr.fabric_code, fr.colour, fr.shade_lot, COUNT(*) AS rolls, "
    "dec_round(dec_sum(fr.inspected_m), 3) AS inspected_m, "
    "dec_round(COALESCE(dec_sum(held.metres), '0'), 3) AS held_m, "
    "dec_round(dec_sub(dec_sum(fr.inspected_m), COALESCE(dec_sum(held.metres), '0')), 3) AS free_m "
    "FROM fabric_rolls fr LEFT JOIN (SELECT roll_id, dec_sum(metres) AS metres "
    "FROM reservations WHERE status IN ('held','issued') GROUP BY roll_id) held "
    "ON held.roll_id = fr.id WHERE fr.status IN ('inspected','reserved') "
    "GROUP BY fr.fabric_code, fr.colour, fr.shade_lot "
    "ORDER BY fr.fabric_code, fr.colour, fr.shade_lot",
    "held-metres-by-order-lot | Held reservation metres by order and shade lot | SELECT "
    "po.code AS po, fr.shade_lot, COUNT(*) AS reservations, "
    "dec_round(dec_sum(r.metres), 3) AS held_m FROM reservations r "
    "JOIN purchase_orders po ON po.id = r.po_id "
    "JOIN fabric_rolls fr ON fr.id = r.roll_id WHERE r.status = 'held' "
    "GROUP BY po.id, fr.shade_lot ORDER BY po.code, held_m COLLATE DEC DESC",
    "rolls-received-recently | Rolls received in the last seven days by fabric | SELECT "
    "fabric_code, colour, COUNT(*) AS rolls, "
    "dec_round(dec_sum(length_m), 3) AS metres, MAX(received_date) AS latest_received "
    "FROM fabric_rolls WHERE received_date > date(:as_of, '-7 days') "
    "AND received_date <= :as_of GROUP BY fabric_code, colour "
    "ORDER BY fabric_code, colour",
    "operators-by-grade-line | Active operators by line, grade and status | SELECT "
    "l.code AS line, lo.skill_grade, lo.status, COUNT(*) AS operators, "
    "dec_avg(lo.efficiency_bp, 0) AS avg_efficiency_bp FROM line_operators lo "
    "JOIN sewing_lines l ON l.id = lo.line_id "
    "GROUP BY l.id, lo.skill_grade, lo.status ORDER BY l.code, lo.skill_grade, lo.status ",
    "attendance-by-line-month | Recorded attendance and output by line and month | SELECT "
    "l.code AS line, substr(pe.entry_date, 1, 7) AS month, COUNT(*) AS entry_hours, "
    "dec_avg(pe.operators_present) AS avg_present, l.operators AS staffed, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects "
    "FROM production_entries pe JOIN sewing_lines l ON l.id = pe.line_id "
    "GROUP BY l.id, month ORDER BY month DESC, l.code",
    "skill-coverage-by-skill | Certified operators and expiry horizon by skill | SELECT "
    "skill, COUNT(DISTINCT operator_code) AS operators, "
    "COUNT(DISTINCT CASE WHEN level = 'advanced' THEN operator_code END) AS advanced, "
    "SUM(CASE WHEN expiry_date <= date(:as_of, '+90 days') THEN 1 ELSE 0 END) AS expiring_soon "
    "FROM operator_certifications WHERE status = 'active' AND expiry_date >= :as_of "
    "GROUP BY skill ORDER BY operators, skill",
    "peak-interval-by-meter-month | Largest consumption interval by meter and month | SELECT "
    "m.code AS meter, m.kind, substr(r.reading_date, 1, 7) AS month, COUNT(*) AS readings, "
    "dec_round(dec_sum(r.consumption), 3) AS consumption, "
    "dec_round(dec_max(r.consumption), 3) AS peak_interval, "
    "SUM(r.cost_cents) AS cost_cents FROM meter_readings r "
    "JOIN utility_meters m ON m.id = r.meter_id "
    "WHERE r.status = 'recorded' AND r.consumption COLLATE DEC > '0' "
    "GROUP BY m.id, month ORDER BY month DESC, peak_interval COLLATE DEC DESC",
    "wash-chemical-by-recipe | Liquor and chemical load by wash recipe | SELECT "
    "wr.code AS recipe, wr.process, COUNT(wb.id) AS batches, "
    "dec_round(dec_sum(wb.garment_weight_kg), 3) AS garment_kg, "
    "dec_round(dec_sum(dec_mul(wb.garment_weight_kg, wr.liquor_ratio)), 3) "
    "AS liquor_litres, "
    "dec_round(dec_div(dec_sum(dec_mul(wb.garment_weight_kg, wr.liquor_ratio, "
    "wr.dose_g_per_litre)), 1000), 3) AS chemical_kg "
    "FROM wash_batches wb JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status IN ('done','failed') GROUP BY wr.id "
    "ORDER BY chemical_kg COLLATE DEC DESC, wr.code",
    "wash-shrinkage-by-recipe | Average shrinkage against target by wash recipe | SELECT "
    "wr.code AS recipe, wr.target_shrinkage_bp, COUNT(wb.id) AS done_batches, "
    "dec_avg(wb.shrinkage_bp, 0) AS avg_shrinkage_bp, "
    "dec_round(dec_div(dec_sub(dec_sum(wb.shrinkage_bp), "
    "dec_mul(COUNT(wb.shrinkage_bp), wr.target_shrinkage_bp)), "
    "COUNT(wb.shrinkage_bp)), 0) AS drift_bp, "
    "SUM(CASE WHEN wb.result = 'fail' THEN 1 ELSE 0 END) AS failed_results "
    "FROM wash_batches wb JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status = 'done' GROUP BY wr.id ORDER BY drift_bp DESC, wr.code",
    "downtime-by-machine-month | Breakdown downtime by machine and month | SELECT "
    "m.code AS machine, m.kind, substr(j.completed_date, 1, 7) AS month, "
    "COUNT(j.id) AS breakdowns, SUM(j.downtime_minutes) AS downtime_minutes, "
    "dec_round(dec_div(SUM(j.downtime_minutes), 60), 2) AS downtime_hours, "
    "SUM(j.cost_cents) AS cost_cents FROM maintenance_jobs j "
    "JOIN machines m ON m.id = j.machine_id "
    "WHERE j.status = 'done' AND j.kind = 'breakdown' "
    "GROUP BY m.id, month ORDER BY month DESC, downtime_minutes DESC, m.code",
    "maintenance-backlog-by-kind | Open maintenance backlog ageing by job kind | SELECT "
    "kind, COUNT(*) AS open_jobs, "
    "SUM(CASE WHEN scheduled_date < :as_of THEN 1 ELSE 0 END) AS overdue_jobs, "
    "MIN(scheduled_date) AS oldest_scheduled, "
    "dec_avg(CAST(julianday(:as_of) - julianday(scheduled_date) AS INTEGER), 1) AS avg_age_days "
    "FROM maintenance_jobs WHERE status IN ('scheduled','in_progress') "
    "GROUP BY kind ORDER BY kind",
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
    "ORDER BY MIN(julianday(:as_of) - julianday(installed_date))",
    "defect-trend-by-category-month | Defects and severity weight by category and month | "
    "SELECT d.category, substr(COALESCE(i.inspected_date, substr(i.created_at, 1, 10)), 1, 7) "
    "AS month, SUM(d.count) AS defects, "
    "SUM(d.count * CASE d.severity WHEN 'critical' THEN 5 WHEN 'major' THEN 2 ELSE 1 END) "
    "AS weighted_defects, "
    "SUM(CASE WHEN d.severity = 'critical' THEN d.count ELSE 0 END) AS critical_defects "
    "FROM defect_records d JOIN inspections i ON i.id = d.inspection_id "
    "GROUP BY d.category, month ORDER BY month DESC, defects DESC, d.category",
    "inspector-density-by-month | Inspector accept rate and defect density by month | "
    "SELECT COALESCE(NULLIF(inspector, ''), 'unrecorded') AS inspector, "
    "substr(inspected_date, 1, 7) AS month, COUNT(*) AS lots, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
    + rt.pct("SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END)", "COUNT(*)", "accept_rate_pct")
    + ", SUM(sample_size) AS sampled, SUM(defects_found) AS defects, "
    + rt.pct("SUM(defects_found)", "SUM(sample_size)", "defects_per_hundred")
    + "FROM inspections WHERE status = 'closed' AND inspected_date IS NOT NULL "
    "GROUP BY inspector, month ORDER BY month DESC, inspector",
    "rework-queue-by-defect-age | Open rework pieces by defect code and age bucket | "
    "SELECT defect_code, "
    "CASE WHEN julianday(:as_of) - julianday(opened_date) <= 7 THEN '0_7_days' "
    "WHEN julianday(:as_of) - julianday(opened_date) <= 14 THEN '8_14_days' "
    "WHEN julianday(:as_of) - julianday(opened_date) <= 30 THEN '15_30_days' "
    "ELSE 'over_30_days' END AS age_bucket, "
    "COUNT(*) AS orders, SUM(quantity) AS pieces, MIN(opened_date) AS oldest_opened "
    "FROM rework_orders WHERE status IN ('open','in_progress') "
    "GROUP BY defect_code, age_bucket "
    "ORDER BY defect_code, MIN(julianday(:as_of) - julianday(opened_date))",
)
