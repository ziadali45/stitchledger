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
