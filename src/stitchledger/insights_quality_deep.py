"""Quality-deep reports: inspection, defect and rework performance.

Declared SQL rows over the shared runner. Inspections, defect
records, rework orders and fabric tests carry the quality record;
these reports state pass rates, defect concentration and backlog
from those records by buyer, style, inspector and category.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

QUALITY_DEEP_REPORTS: tuple[Report, ...] = reports(
    declared_sql(
        "inspection-pass-by-buyer | Final inspection pass rate by buyer | SELECT "
        "b.code AS buyer, COUNT(i.id) AS inspections, ",
        rt.ACCEPTED_SUM,
        "SUM(CASE WHEN i.result = 'reject' THEN 1 ELSE 0 END) AS rejected, "
        "SUM(i.defects_found) AS defects FROM inspections i "
        "JOIN purchase_orders po ON po.id = i.po_id JOIN buyers b ON b.id = po.buyer_id "
        "WHERE i.kind = 'final' GROUP BY b.code ORDER BY rejected DESC, buyer",
    ),
    declared_sql(
        "inspection-pass-by-style | Inspection outcomes by style and kind | SELECT "
        "st.code AS style, i.kind, COUNT(i.id) AS inspections, ",
        rt.ACCEPTED_SUM,
        "SUM(i.lot_size) AS lot_pieces FROM inspections i "
        "JOIN purchase_orders po ON po.id = i.po_id JOIN styles st ON st.id = po.style_id "
        "GROUP BY st.code, i.kind ORDER BY inspections DESC, style",
    ),
    "inspector-workload-outcomes | Inspections and defects found by inspector | SELECT "
    "inspector, COUNT(*) AS inspections, SUM(sample_size) AS sampled, "
    "SUM(defects_found) AS defects_found, "
    "SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected "
    "FROM inspections WHERE inspector != '' "
    "GROUP BY inspector ORDER BY inspections DESC, inspector",
    "defect-severity-by-style | Defect severity counts by style | SELECT "
    "st.code AS style, dr.severity, SUM(dr.count) AS defects "
    + rt.DEFECT_INSPECTION_FROM
    + "JOIN purchase_orders po ON po.id = i.po_id "
    "JOIN styles st ON st.id = po.style_id "
    "GROUP BY st.code, dr.severity ORDER BY defects DESC, style",
    "defect-code-frequency | Most frequent defect codes overall | SELECT "
    "defect_code, category, SUM(count) AS defects, "
    "COUNT(DISTINCT inspection_id) AS inspections FROM defect_records "
    "GROUP BY defect_code, category ORDER BY defects DESC, defect_code",
    "rework-ageing-by-status | Rework orders by status with oldest opened date | SELECT "
    "status, COUNT(*) AS orders, SUM(quantity) AS pieces, MIN(opened_date) AS oldest_opened, "
    "MAX(CAST(julianday(:as_of) - julianday(opened_date) AS INTEGER)) AS oldest_days "
    "FROM rework_orders GROUP BY status ORDER BY oldest_days DESC, status",
    "rework-closure-rate | Rework closed share by defect code | SELECT "
    "defect_code, COUNT(*) AS orders, "
    "SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) AS closed, "
    "SUM(quantity) AS pieces FROM rework_orders "
    "GROUP BY defect_code ORDER BY orders DESC, defect_code",
    "fabric-test-verdicts | Fabric test verdicts by kind | SELECT "
    "kind, verdict, COUNT(*) AS tests FROM fabric_tests "
    "GROUP BY kind, verdict ORDER BY kind, verdict",
    "fabric-test-open-ageing | Open fabric tests by kind with oldest created | SELECT "
    "kind, COUNT(*) AS open_tests, MIN(date(created_at)) AS oldest_created "
    "FROM fabric_tests WHERE status = 'open' "
    "GROUP BY kind ORDER BY oldest_created, kind",
    "roll-inspection-points | Fabric roll points per hundred metres by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, SUM(points) AS points, "
    "dec_sum(length_m) AS length_m FROM fabric_rolls WHERE supplier != '' "
    "GROUP BY supplier ORDER BY points DESC, supplier",
    "audit-finding-severity | Audit findings by category and severity | SELECT "
    "category, severity, status, COUNT(*) AS findings FROM audit_findings "
    "GROUP BY category, severity, status ORDER BY findings DESC, category",
    "capa-closure-by-owner | CAPA actions by owner and status | SELECT "
    "owner, status, COUNT(*) AS actions, MIN(due_date) AS soonest_due "
    "FROM capa_actions GROUP BY owner, status ORDER BY soonest_due, owner",
    "fit-comment-severity | Fit comments by area and severity | SELECT "
    "area, severity, status, COUNT(*) AS comments FROM fit_comments "
    "GROUP BY area, severity, status ORDER BY comments DESC, area",
    "sample-decision-turnaround | Sample rounds by decision status | SELECT "
    "kind, status, COUNT(*) AS samples, MIN(sent_date) AS earliest_sent, "
    "MAX(round_no) AS max_round FROM samples "
    "GROUP BY kind, status ORDER BY kind, status",
    "certificate-expiry-horizon | Certificates expiring by kind within a year | SELECT "
    "kind, COUNT(*) AS certificates, MIN(expiry_date) AS soonest_expiry "
    "FROM certificates WHERE status = 'valid' "
    "AND julianday(expiry_date) - julianday(:as_of) BETWEEN 0 AND 365 "
    "GROUP BY kind ORDER BY soonest_expiry, kind",
    "chemical-restriction-coverage | Chemical restrictions by substance and status | SELECT "
    "substance, status, COUNT(*) AS restrictions FROM chemical_restrictions "
    "GROUP BY substance, status ORDER BY substance, status",
    "grade-rule-coverage | Grade rules per style and measurement | SELECT "
    "st.code AS style, gr.measurement, COUNT(gr.id) AS sizes "
    "FROM grade_rules gr JOIN styles st ON st.id = gr.style_id "
    "GROUP BY st.code, gr.measurement ORDER BY style, gr.measurement",
    "operator-certification-levels | Operator certifications by skill and level | SELECT "
    "skill, level, status, COUNT(*) AS certifications FROM operator_certifications "
    "GROUP BY skill, level, status ORDER BY skill, level",
    "line-operator-skill-mix | Line operators by line and skill grade | SELECT "
    "sl.code AS line, lo.skill_grade, COUNT(lo.id) AS operators, "
    "dec_avg(lo.efficiency_bp) AS avg_efficiency_bp FROM line_operators lo "
    "JOIN sewing_lines sl ON sl.id = lo.line_id WHERE lo.status = 'active' "
    "GROUP BY sl.code, lo.skill_grade ORDER BY line, lo.skill_grade",
    "finishing-defect-rate-by-order | Finishing defects per hundred by order | SELECT "
    "po.code AS po, SUM(fe.quantity) AS quantity, SUM(fe.defects) AS defects, "
    + rt.bp("SUM(fe.defects)", "SUM(fe.quantity)", "defect_rate_bp", zero=True)
    + "FROM finishing_entries fe "
    "JOIN purchase_orders po ON po.id = fe.po_id "
    "GROUP BY po.code ORDER BY defect_rate_bp DESC, po",
    declared_sql(
        "wash-shrinkage-target-gap | Wash shrinkage against recipe target by batch status | SELECT "
        "wb.status, COUNT(wb.id) AS batches, dec_avg(wb.shrinkage_bp) AS avg_shrinkage_bp, "
        "dec_avg(wr.target_shrinkage_bp) AS avg_target_bp FROM wash_batches wb ",
        rt.WASH_RECIPE_JOIN,
        "GROUP BY wb.status ORDER BY wb.status",
    ),
    "barcode-status-mix | Barcode assignments by status and style category | SELECT "
    "st.category, ba.status, COUNT(ba.id) AS barcodes FROM barcode_assignments ba "
    "JOIN styles st ON st.id = ba.style_id "
    "GROUP BY st.category, ba.status ORDER BY barcodes DESC, st.category",
    "label-serial-ranges | Label serial ranges by kind | SELECT "
    "kind, COUNT(*) AS batches, MIN(start_serial) AS first_serial, "
    "MAX(start_serial + label_count - 1) AS last_serial, SUM(label_count) AS labels "
    "FROM label_batches GROUP BY kind ORDER BY labels DESC, kind",
    "trim-stock-status-value | Trim stock value by status | SELECT "
    "status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    + rt.TRIM_VALUE_SUM
    + "GROUP BY status ORDER BY value_cents DESC, status",
    "remnant-ageing-by-colour | Available remnants by colour with total metres | SELECT "
    "colour, COUNT(*) AS remnants, dec_sum(metres) AS metres, "
    "MIN(date(created_at)) AS oldest_created FROM remnants "
    "WHERE status = 'available' GROUP BY colour ORDER BY remnants DESC, colour",
)
