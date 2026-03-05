"""Laboratory and compliance reports for the weekly quality meeting.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`.
Fabric-test verdicts, inspection rejects, audit findings, certificates
and label claims each answer one meeting question from recorded rows,
with the as-of date bound so a past week reruns exactly.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

LAB_COMPLIANCE_REPORTS: tuple[Report, ...] = reports(
    "lab-failures-by-supplier-kind | Failed fabric tests by supplier and test kind | "
    "SELECT fr.supplier, ft.kind, COUNT(ft.id) AS failures, "
    "dec_avg(ft.result_value) AS avg_result, dec_max(ft.limit_value) AS highest_limit "
    "FROM fabric_tests ft JOIN fabric_rolls fr ON fr.id = ft.roll_id "
    "WHERE ft.verdict = 'fail' AND fr.supplier != '' "
    "GROUP BY fr.supplier, ft.kind ORDER BY failures DESC, fr.supplier, ft.kind",
    "lab-open-tests-by-supplier | Open fabric tests by supplier with oldest roll receipt | "
    "SELECT fr.supplier, COUNT(ft.id) AS open_tests, MIN(fr.received_date) AS oldest_roll, "
    "MAX(CAST(julianday(:as_of) - julianday(fr.received_date) AS INTEGER)) AS oldest_age_days "
    "FROM fabric_tests ft JOIN fabric_rolls fr ON fr.id = ft.roll_id "
    "WHERE ft.status = 'open' AND fr.supplier != '' AND fr.received_date != '' "
    "GROUP BY fr.supplier ORDER BY oldest_age_days DESC, fr.supplier",
    "lab-result-margin-by-kind | Closed fabric test result margin over limit by kind | "
    "SELECT kind, COUNT(*) AS tests, "
    "SUM(CASE WHEN verdict = 'pass' THEN 1 ELSE 0 END) AS passed, "
    "SUM(CASE WHEN verdict = 'fail' THEN 1 ELSE 0 END) AS failed, "
    "dec_avg(dec_sub(result_value, limit_value)) AS avg_result_minus_limit "
    "FROM fabric_tests WHERE status = 'closed' "
    "GROUP BY kind ORDER BY failed DESC, kind",
    "rolls-without-lab-tests | Inspected or reserved rolls with no fabric test by fabric | "
    "SELECT fr.fabric_code, fr.supplier, COUNT(fr.id) AS untested_rolls, "
    "dec_sum(fr.length_m) AS length_m FROM fabric_rolls fr "
    "LEFT JOIN fabric_tests ft ON ft.roll_id = fr.id "
    "WHERE ft.id IS NULL AND fr.status IN ('inspected', 'reserved') "
    "GROUP BY fr.fabric_code, fr.supplier ORDER BY untested_rolls DESC, fr.fabric_code",
    "lab-retest-kinds-by-roll | Rolls tested more than once for the same kind | "
    "SELECT fr.code AS roll, ft.kind, COUNT(ft.id) AS tests, "
    "COUNT(DISTINCT ft.verdict) AS verdicts, "
    "SUM(CASE WHEN ft.verdict = 'fail' THEN 1 ELSE 0 END) AS failures "
    "FROM fabric_tests ft JOIN fabric_rolls fr ON fr.id = ft.roll_id "
    "GROUP BY fr.code, ft.kind HAVING COUNT(ft.id) > 1 "
    "ORDER BY failures DESC, tests DESC, roll, ft.kind",
    "inspection-reject-share-by-kind-month | Inspection reject share by kind and month | "
    "SELECT kind, strftime('%Y-%m', inspected_date) AS inspected_month, "
    "COUNT(*) AS inspections, "
    "SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected, "
    "SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) * 10000 / COUNT(*) AS reject_bp, "
    "SUM(defects_found) AS defects FROM inspections "
    "WHERE status = 'closed' AND inspected_date != '' "
    "GROUP BY kind, inspected_month ORDER BY inspected_month DESC, reject_bp DESC, kind",
    "defect-critical-by-buyer-category | Critical defects by buyer and defect category | "
    "SELECT b.code AS buyer, dr.category, SUM(dr.count) AS critical_defects, "
    "COUNT(DISTINCT dr.inspection_id) AS inspections "
    "FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id "
    "JOIN purchase_orders po ON po.id = i.po_id JOIN buyers b ON b.id = po.buyer_id "
    "WHERE dr.severity = 'critical' "
    "GROUP BY b.code, dr.category ORDER BY critical_defects DESC, buyer, dr.category",
    "rework-repeat-defect-by-bundle | Bundles reworked repeatedly for the same defect | "
    "SELECT b.code AS bundle, rw.defect_code, COUNT(rw.id) AS rework_orders, "
    "SUM(rw.quantity) AS pieces, MIN(rw.opened_date) AS first_opened "
    "FROM rework_orders rw JOIN bundles b ON b.id = rw.bundle_id "
    "GROUP BY b.code, rw.defect_code HAVING COUNT(rw.id) > 1 "
    "ORDER BY rework_orders DESC, pieces DESC, bundle",
)

COMPLIANCE_REPORTS: tuple[Report, ...] = reports(
    "capa-overdue-by-severity-owner | Overdue CAPA actions by finding severity and owner | "
    "SELECT f.severity, ca.owner, COUNT(ca.id) AS overdue_actions, "
    "MIN(ca.due_date) AS oldest_due, "
    "MAX(CAST(julianday(:as_of) - julianday(ca.due_date) AS INTEGER)) AS max_days_overdue "
    "FROM capa_actions ca JOIN audit_findings f ON f.id = ca.finding_id "
    "WHERE ca.status NOT IN ('done', 'verified') AND ca.due_date < :as_of "
    "GROUP BY f.severity, ca.owner ORDER BY max_days_overdue DESC, f.severity, ca.owner",
    "findings-without-capa-by-buyer | Open findings with no CAPA action by buyer and severity | "
    "SELECT b.code AS buyer, f.severity, COUNT(f.id) AS findings, "
    "MIN(f.due_date) AS earliest_due FROM audit_findings f "
    "JOIN buyers b ON b.id = f.buyer_id "
    "LEFT JOIN capa_actions ca ON ca.finding_id = f.id "
    "WHERE ca.id IS NULL AND f.status IN ('open', 'corrective_action') "
    "GROUP BY b.code, f.severity ORDER BY findings DESC, earliest_due, buyer",
    "certificates-expiring-90d-by-issuer | Certificates expiring within ninety days by issuer | "
    "SELECT issuer, kind, COUNT(*) AS certificates, MIN(expiry_date) AS soonest_expiry, "
    "MIN(CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER)) AS days_to_soonest "
    "FROM certificates WHERE status IN ('valid', 'expiring') "
    "AND expiry_date >= :as_of AND expiry_date <= date(:as_of, '+90 days') "
    "GROUP BY issuer, kind ORDER BY soonest_expiry, issuer, kind",
    "chemical-limits-by-applies-unit | Active chemical limits by application and unit | "
    "SELECT applies_to, unit, COUNT(*) AS restrictions, "
    "dec_min(limit_value) AS tightest_limit, dec_max(limit_value) AS loosest_limit, "
    "COUNT(DISTINCT substance) AS substances FROM chemical_restrictions "
    "WHERE status = 'active' AND applies_to != '' "
    "GROUP BY applies_to, unit ORDER BY restrictions DESC, applies_to, unit",
    "samples-critical-comments-by-style | Open critical fit comments by style and sample kind | "
    "SELECT st.code AS style, sm.kind, COUNT(fc.id) AS critical_comments, "
    "MAX(sm.round_no) AS highest_round, MIN(sm.due_date) AS earliest_due "
    "FROM fit_comments fc JOIN samples sm ON sm.id = fc.sample_id "
    "JOIN styles st ON st.id = sm.style_id "
    "WHERE fc.severity = 'critical' AND fc.status = 'open' "
    "GROUP BY st.code, sm.kind ORDER BY critical_comments DESC, style, sm.kind",
    "operator-certs-expiring-90d-by-skill | Operator certifications expiring within ninety days | "
    "SELECT skill, level, COUNT(*) AS certifications, MIN(expiry_date) AS soonest_expiry, "
    "COUNT(DISTINCT operator_code) AS operators FROM operator_certifications "
    "WHERE status = 'active' AND expiry_date >= :as_of "
    "AND expiry_date <= date(:as_of, '+90 days') "
    "GROUP BY skill, level ORDER BY soonest_expiry, skill, level",
    "findings-due-band-by-category | Open audit findings by due band and category | "
    "SELECT category, CASE WHEN due_date < :as_of THEN 'overdue' "
    "WHEN due_date <= date(:as_of, '+30 days') THEN 'due_30d' ELSE 'later' END AS due_band, "
    "COUNT(*) AS findings, SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical "
    "FROM audit_findings WHERE status IN ('open', 'corrective_action') "
    "GROUP BY category, due_band ORDER BY category, due_band",
    "capa-evidence-missing-by-owner | Completed CAPA actions without evidence by owner | "
    "SELECT owner, COUNT(*) AS actions, MIN(due_date) AS earliest_due, "
    "SUM(CASE WHEN status = 'verified' THEN 1 ELSE 0 END) AS verified_without_evidence "
    "FROM capa_actions WHERE status IN ('done', 'verified') AND evidence = '' "
    "GROUP BY owner ORDER BY actions DESC, owner",
)

QUALITY_OPERATION_REPORTS: tuple[Report, ...] = reports(
    "finishing-rework-by-process-order | Finishing rework entries by process and order | "
    "SELECT fe.process, po.code AS po, COUNT(fe.id) AS entries, "
    "SUM(fe.quantity) AS pieces, SUM(fe.defects) AS defects, "
    "MIN(fe.entry_date) AS earliest_entry FROM finishing_entries fe "
    "JOIN purchase_orders po ON po.id = fe.po_id WHERE fe.status = 'rework' "
    "GROUP BY fe.process, po.code ORDER BY pieces DESC, fe.process, po",
    "production-dhu-by-line-week | Defects per hundred by sewing line and week | "
    "SELECT sl.code AS line, strftime('%Y-%W', pe.entry_date) AS entry_week, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
    "SUM(pe.defects) * 10000 / SUM(pe.produced) AS dhu_bp "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "WHERE pe.produced > 0 GROUP BY sl.code, entry_week "
    "ORDER BY entry_week DESC, dhu_bp DESC, line",
    "bundle-open-by-colour-size-stage | Open bundle pieces by colour, size and stage | "
    "SELECT colour, size, stage, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "MIN(date(created_at)) AS oldest_created FROM bundles WHERE status = 'open' "
    "GROUP BY colour, size, stage ORDER BY pieces DESC, colour, size, stage",
    "cut-plan-efficiency-by-order-status | Cut plan efficiency by order and plan status | "
    "SELECT po.code AS po, cp.status, COUNT(cp.id) AS plans, "
    "SUM(cp.planned_qty) AS planned_pieces, "
    "SUM(cp.efficiency_bp) / COUNT(cp.id) AS avg_efficiency_bp, "
    "MIN(cp.efficiency_bp) AS worst_efficiency_bp FROM cut_plans cp "
    "JOIN purchase_orders po ON po.id = cp.po_id WHERE cp.status != 'cancelled' "
    "GROUP BY po.code, cp.status ORDER BY avg_efficiency_bp, po, cp.status",
    "roll-points-band-by-supplier | Inspected rolls by four-point band and supplier | "
    "SELECT supplier, CASE WHEN points <= 20 THEN 'points_0_20' "
    "WHEN points <= 40 THEN 'points_21_40' ELSE 'points_over_40' END AS points_band, "
    "COUNT(*) AS rolls, dec_sum(length_m) AS length_m, SUM(points) AS points "
    "FROM fabric_rolls WHERE supplier != '' AND status != 'received' "
    "GROUP BY supplier, points_band ORDER BY supplier, points_band",
    "reservation-held-by-shade-lot | Held fabric reservations by shade lot and colour | "
    "SELECT fr.shade_lot, fr.colour, COUNT(r.id) AS reservations, "
    "dec_sum(r.metres) AS held_metres, MIN(po.ship_date) AS earliest_ship "
    "FROM reservations r JOIN fabric_rolls fr ON fr.id = r.roll_id "
    "JOIN purchase_orders po ON po.id = r.po_id WHERE r.status = 'held' "
    "GROUP BY fr.shade_lot, fr.colour ORDER BY earliest_ship, fr.shade_lot, fr.colour",
    "trim-stock-by-unit-status | Trim stock quantity and value by unit and status | "
    "SELECT unit, status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS value_cents, "
    "SUM(CASE WHEN quantity = 0 THEN 1 ELSE 0 END) AS empty_items "
    "FROM trim_stock GROUP BY unit, status ORDER BY value_cents DESC, unit, status",
)
