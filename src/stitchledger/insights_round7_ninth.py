"""Round-7 insight reports, ninth family: status pipelines.

Declared SQL rows over the shared runner: order status pipeline,
production status mix, inspection status flow, carton status
flow, invoice status flow, style status mix, roll status flow,
trim status flow, sample status flow, certificate status mix,
machine status flow and maintenance status flow -- pipeline
groupings the earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_NINTH_REPORTS: tuple[Report, ...] = reports(
    "order-status-pipeline | Orders and value by status pipeline stage | SELECT "
    "status, COUNT(*) AS orders, SUM(quantity) AS pieces, "
    "SUM(quantity * unit_price_cents) AS value_cents, "
    "MIN(ship_date) AS earliest_ship, MAX(ship_date) AS latest_ship "
    "FROM purchase_orders GROUP BY status ORDER BY value_cents DESC, status",
    "production-line-status-mix | Sewing lines by status with operators | SELECT "
    "sl.status, COUNT(DISTINCT sl.id) AS lines, "
    "COUNT(DISTINCT lo.operator_code) AS operators "
    "FROM sewing_lines sl LEFT JOIN line_operators lo ON lo.line_id = sl.id "
    "GROUP BY sl.status ORDER BY lines DESC, sl.status",
    "inspection-kind-result-flow | Inspections by kind and result flow | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(sample_size) AS sampled, "
    "SUM(defects_found) AS defects FROM inspections "
    "GROUP BY kind, result ORDER BY kind, inspections DESC",
    "carton-status-flow | Cartons by status with pieces and weight | SELECT "
    "status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY status ORDER BY pieces DESC, status",
    "invoice-status-flow | Invoices by status with billed and paid | SELECT "
    "status, COUNT(*) AS invoices, SUM(amount_cents) AS billed_cents, "
    "SUM(paid_cents) AS paid_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices GROUP BY status ORDER BY billed_cents DESC, status",
    "style-category-status-mix | Styles by category with order cover | SELECT "
    "s.category, COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS orders, "
    "COALESCE(SUM(po.quantity), 0) AS pieces "
    "FROM styles s LEFT JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category ORDER BY pieces DESC, s.category",
    "roll-status-flow | Fabric rolls by status with length | SELECT "
    "status, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "CAST(AVG(points) AS INTEGER) AS avg_points "
    "FROM fabric_rolls GROUP BY status ORDER BY length_m COLLATE DEC DESC, status",
    "trim-status-flow | Trim stock by status with value | SELECT "
    "status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY status ORDER BY stock_value_cents DESC, status",
    "sample-status-flow | Samples by status and kind | SELECT "
    "status, kind, COUNT(*) AS samples, CAST(AVG(round_no) AS INTEGER) AS avg_round "
    "FROM samples GROUP BY status, kind ORDER BY status, samples DESC",
    "certificate-kind-status-mix | Certificates by kind with in-date cover | SELECT "
    "kind, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date >= :as_of THEN 1 ELSE 0 END) AS in_date, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY kind ORDER BY expired DESC, kind",
    "machine-status-flow | Machines by status and kind | SELECT "
    "status, kind, COUNT(*) AS machines FROM machines "
    "GROUP BY status, kind ORDER BY status, machines DESC",
    "maintenance-status-flow | Maintenance jobs by status with downtime | SELECT "
    "status, COUNT(*) AS jobs, SUM(downtime_minutes) AS downtime_minutes, "
    "SUM(cost_cents) AS cost_cents FROM maintenance_jobs "
    "GROUP BY status ORDER BY jobs DESC, status",
)
