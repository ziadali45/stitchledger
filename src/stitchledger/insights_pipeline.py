"""Pipeline and data-quality reports: assertion history and gaps.

Declared SQL rows over the shared runner. Pipeline runs and bundle
imports carry lineage fields (actor, assertion, violations, refusal
rate), so these reports state data-quality health from recorded
runs instead of re-deriving it; the gap reports name records whose
expected companion rows are missing.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import OPEN_ORDER_FILTER, ORDER_BUYER_FROM, Report, reports
from stitchledger.sql_fragments import declared_sql

PIPELINE_REPORTS: tuple[Report, ...] = reports(
    "pipeline-assertion-history | Assertion pass and fail counts by pipeline kind | SELECT "
    "kind, COUNT(*) AS runs, "
    "SUM(CASE WHEN assertion = 'pass' THEN 1 ELSE 0 END) AS passes, "
    "SUM(CASE WHEN assertion = 'fail' THEN 1 ELSE 0 END) AS fails, "
    "MAX(violations) AS worst_violations, MAX(finished_at) AS last_finished "
    "FROM pipeline_runs WHERE assertion != '' GROUP BY kind ORDER BY fails DESC, kind",
    "pipeline-latest-violations | Latest recorded violations per assertion kind | SELECT "
    "kind, violations, assertion, actor, finished_at FROM pipeline_runs "
    "WHERE id IN (SELECT MAX(id) FROM pipeline_runs WHERE assertion != '' GROUP BY kind) "
    "ORDER BY violations DESC, kind",
    "pipeline-run-actors | Pipeline runs and failures by actor | SELECT "
    "actor, COUNT(*) AS runs, COUNT(DISTINCT kind) AS kinds, "
    "SUM(CASE WHEN assertion = 'fail' THEN 1 ELSE 0 END) AS failed_assertions, "
    "MAX(finished_at) AS last_run FROM pipeline_runs "
    "GROUP BY actor ORDER BY runs DESC, actor",
    "bundle-import-refusal-rate | Bundle import applied and refused rows by actor | SELECT "
    "actor, COUNT(*) AS imports, SUM(applied) AS applied, SUM(refused) AS refused, "
    + rt.bp("SUM(refused)", "SUM(applied) + SUM(refused)", "refusal_rate_bp", zero=True)
    + "FROM bundle_imports GROUP BY actor ORDER BY refusal_rate_bp DESC, actor",
    "bundle-import-recent | Most recent bundle imports with refusal rate | SELECT "
    "id, actor, applied, refused, refusal_rate_bp, created_at FROM bundle_imports "
    "ORDER BY id DESC",
    declared_sql(
        "orders-without-matrix-lines | Open orders with no colour-size matrix lines | SELECT "
        "po.code AS po, b.code AS buyer, po.quantity, "
        "po.ship_date ",
        ORDER_BUYER_FROM,
        OPEN_ORDER_FILTER,
        "AND NOT EXISTS (SELECT 1 FROM po_lines pl WHERE pl.po_id = po.id) "
        "ORDER BY po.ship_date, po.code",
    ),
    declared_sql(
        "styles-without-bom | Styles with no bill of materials lines | SELECT "
        "s.code AS style, s.category, s.status, COUNT(po.id) AS orders ",
        rt.STYLE_ORDER_LEFT_FROM,
        "WHERE NOT EXISTS (SELECT 1 FROM bom_lines bl WHERE bl.style_id = s.id) "
        "GROUP BY s.code, s.category, s.status ORDER BY orders DESC, style",
    ),
    declared_sql(
        "styles-without-operations | Styles with no sewing operation sequence | SELECT "
        "s.code AS style, s.category, s.smv_minutes, COUNT(po.id) AS orders ",
        rt.STYLE_ORDER_LEFT_FROM,
        "WHERE NOT EXISTS (SELECT 1 FROM operations op WHERE op.style_id = s.id) "
        "GROUP BY s.code, s.category, s.smv_minutes ORDER BY orders DESC, style",
    ),
    "buyers-without-orders | Buyers with no purchase orders recorded | SELECT "
    "b.code AS buyer, b.country, b.status, b.payment_terms_days "
    "FROM buyers b WHERE NOT EXISTS "
    "(SELECT 1 FROM purchase_orders po WHERE po.buyer_id = b.id) "
    "ORDER BY buyer",
    "lines-without-operators | Sewing lines with no active operators rostered | SELECT "
    "sl.code AS line, sl.operators AS planned_operators, sl.status "
    "FROM sewing_lines sl WHERE sl.status = 'active' AND NOT EXISTS "
    "(SELECT 1 FROM line_operators lo WHERE lo.line_id = sl.id AND lo.status = 'active') "
    "ORDER BY line",
    "machines-without-maintenance | Machines with no maintenance job recorded | SELECT "
    "m.code AS machine, m.kind, m.installed_date, m.status "
    "FROM machines m WHERE NOT EXISTS "
    "(SELECT 1 FROM maintenance_jobs mj WHERE mj.machine_id = m.id) "
    "ORDER BY m.installed_date, machine",
    "meters-without-readings | Utility meters with no readings recorded | SELECT "
    "um.code AS meter, um.kind, um.unit, um.status "
    "FROM utility_meters um WHERE NOT EXISTS "
    "(SELECT 1 FROM meter_readings mr WHERE mr.meter_id = um.id) "
    "ORDER BY meter",
    "findings-without-capa | Audit findings with no CAPA action raised | SELECT "
    "af.code AS finding, af.category, af.severity, af.due_date, af.status "
    "FROM audit_findings af WHERE af.status NOT IN ('closed', 'verified') "
    "AND NOT EXISTS (SELECT 1 FROM capa_actions ca WHERE ca.finding_id = af.id) "
    "ORDER BY af.due_date, finding",
    "samples-without-comments | Sent samples awaiting fit comments by age | SELECT "
    "s.code AS sample, st.code AS style, s.kind, s.sent_date, s.due_date, "
    "CAST(julianday(:as_of) - julianday(s.sent_date) AS INTEGER) AS age_days "
    "FROM samples s JOIN styles st ON st.id = s.style_id "
    "WHERE s.status = 'sent' AND NOT EXISTS "
    "(SELECT 1 FROM fit_comments fc WHERE fc.sample_id = s.id) "
    "ORDER BY age_days DESC, sample",
    "cartons-unshipped-age | Packed cartons not yet linked to a shipment | SELECT "
    "c.code AS carton, po.code AS po, c.quantity, c.colour, "
    "CAST(julianday(:as_of) - julianday(date(c.created_at)) AS INTEGER) AS age_days "
    "FROM cartons c JOIN purchase_orders po ON po.id = c.po_id "
    "WHERE c.status = 'packed' AND NOT EXISTS "
    "(SELECT 1 FROM shipment_cartons sc WHERE sc.carton_id = c.id) "
    "ORDER BY age_days DESC, carton",
    "invoices-unpaid-age-buckets | Unpaid invoice value by overdue age bucket | SELECT b.currency, "
    "CASE WHEN julianday(:as_of) - julianday(i.due_date) <= 0 THEN 'current' "
    "WHEN julianday(:as_of) - julianday(i.due_date) <= 30 THEN '1_30' "
    "WHEN julianday(:as_of) - julianday(i.due_date) <= 60 THEN '31_60' "
    "ELSE 'over_60' END AS age_bucket, COUNT(*) AS invoices, "
    + rt.OUTSTANDING_SUM
    + "FROM invoices i JOIN buyers b ON b.id=i.buyer_id WHERE i.status NOT IN ('paid', 'void') "
    "GROUP BY b.currency, age_bucket ORDER BY outstanding_cents DESC",
    "certificates-by-kind-status | Certificates by kind and status with soonest expiry | SELECT "
    "kind, status, COUNT(*) AS certificates, MIN(expiry_date) AS soonest_expiry "
    "FROM certificates GROUP BY kind, status ORDER BY soonest_expiry, kind",
    "operator-cert-expiring | Operator certifications expiring within ninety days | SELECT "
    "operator_code, skill, level, expiry_date, "
    "CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER) AS days_left "
    "FROM operator_certifications WHERE status = 'active' "
    "AND julianday(expiry_date) - julianday(:as_of) BETWEEN 0 AND 90 "
    "ORDER BY days_left, operator_code",
    "subcontract-open-age | Open subcontract orders by age and outstanding pieces | SELECT "
    "so.code AS subcontract, so.vendor, so.process, so.quantity, "
    "so.quantity - so.received_qty - so.rejected_qty AS outstanding, so.due_date, "
    "CAST(julianday(:as_of) - julianday(so.sent_date) AS INTEGER) AS age_days "
    "FROM subcontract_orders so WHERE so.status IN ('sent', 'partially_received') "
    "ORDER BY age_days DESC, subcontract",
    declared_sql(
        "wash-batches-open | Planned and running wash batches by recipe | SELECT "
        "wr.code AS recipe, wr.process, wb.status, COUNT(*) AS batches, "
        "SUM(wb.quantity) AS garments FROM wash_batches wb ",
        rt.WASH_RECIPE_JOIN,
        "WHERE wb.status IN ('planned', 'running') "
        "GROUP BY wr.code, wr.process, wb.status ORDER BY garments DESC, recipe",
    ),
    "label-batches-void-share | Label batches and void share by kind | SELECT "
    "kind, COUNT(*) AS batches, SUM(label_count) AS labels, "
    "SUM(CASE WHEN status = 'void' THEN label_count ELSE 0 END) AS void_labels "
    "FROM label_batches GROUP BY kind ORDER BY labels DESC, kind",
    "barcode-coverage-by-style | Barcode assignments per style against matrix sizes | SELECT "
    "st.code AS style, COUNT(DISTINCT ba.id) AS barcodes, "
    "COUNT(DISTINCT ba.colour || '/' || ba.size) AS colour_sizes "
    "FROM styles st LEFT JOIN barcode_assignments ba ON ba.style_id = st.id "
    "GROUP BY st.code ORDER BY barcodes, style",
    "trim-low-stock-value | Low and exhausted trim stock by value at risk | SELECT "
    "item_code, status, quantity, unit, quantity * unit_cost_cents AS value_cents "
    "FROM trim_stock WHERE status IN ('low', 'exhausted') "
    "ORDER BY value_cents DESC, item_code",
    "freight-quotes-stale-active | Active freight quotes past their validity date | SELECT "
    "code, carrier, method, origin, destination, valid_until, "
    "CAST(julianday(:as_of) - julianday(valid_until) AS INTEGER) AS days_expired "
    "FROM freight_quotes WHERE status = 'active' AND valid_until < :as_of "
    "ORDER BY days_expired DESC, code",
    "amendments-pending-age | Proposed and approved amendments awaiting application | SELECT "
    "oa.code AS amendment, po.code AS po, oa.kind, oa.status, "
    "CAST(julianday(:as_of) - julianday(date(oa.created_at)) AS INTEGER) AS age_days "
    "FROM order_amendments oa JOIN purchase_orders po ON po.id = oa.po_id "
    "WHERE oa.status IN ('proposed', 'approved') "
    "ORDER BY age_days DESC, amendment",
)
