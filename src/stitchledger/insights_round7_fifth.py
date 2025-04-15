"""Round-7 insight reports, fifth family: value and velocity.

Declared SQL rows over the shared runner: buyer value velocity,
line defect velocity, inspection kind velocity, carton value
density, invoice ageing velocity, style velocity, roll velocity,
trim velocity, sample velocity, certificate velocity, machine
velocity and meter velocity -- counts and value per stated
period grouping the earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_FIFTH_REPORTS: tuple[Report, ...] = reports(
    "buyer-order-velocity-by-month | Orders and value by buyer and order month | SELECT "
    "b.code AS buyer, substr(po.order_date, 1, 7) AS order_month, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "GROUP BY b.code, order_month ORDER BY order_month DESC, value_cents DESC",
    "line-defect-velocity-by-week | Defects by line and production week | SELECT "
    "sl.code AS line, strftime('%Y-W%W', pe.entry_date) AS week, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code, week ORDER BY week DESC, defects DESC",
    "inspection-velocity-by-kind-month | Inspections by kind and month | SELECT "
    "kind, substr(inspected_date, 1, 7) AS month, COUNT(*) AS inspections, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
    "SUM(defects_found) AS defects FROM inspections "
    "WHERE inspected_date != '' GROUP BY kind, month "
    "ORDER BY month DESC, inspections DESC",
    "carton-value-density-by-colour | Carton pieces and weight density by colour | SELECT "
    "colour, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg, "
    "CAST(AVG(quantity) AS INTEGER) AS avg_pieces_per_carton "
    "FROM cartons GROUP BY colour ORDER BY pieces DESC, colour",
    "invoice-velocity-by-month | Invoices billed and paid by issue month | SELECT "
    "substr(issued_date, 1, 7) AS issue_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS billed_cents, SUM(paid_cents) AS paid_cents "
    "FROM invoices WHERE status != 'void' "
    "GROUP BY issue_month ORDER BY issue_month DESC",
    "style-velocity-by-category-month | Orders by style category and order month | SELECT "
    "s.category, substr(po.order_date, 1, 7) AS order_month, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category, order_month ORDER BY order_month DESC, pieces DESC",
    "roll-receipt-velocity-by-month | Fabric rolls received by month and supplier | SELECT "
    "substr(received_date, 1, 7) AS received_month, supplier, COUNT(*) AS rolls, "
    "dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE received_date != '' "
    "GROUP BY received_month, supplier ORDER BY received_month DESC, length_m COLLATE DEC DESC",
    "trim-stock-velocity-by-unit | Trim quantity and value velocity by unit | SELECT "
    "unit, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents, "
    "CAST(AVG(unit_cost_cents) AS INTEGER) AS avg_unit_cost_cents "
    "FROM trim_stock WHERE status != 'exhausted' "
    "GROUP BY unit ORDER BY stock_value_cents DESC",
    "sample-velocity-by-kind-month | Samples sent by kind and month | SELECT "
    "kind, substr(sent_date, 1, 7) AS sent_month, COUNT(*) AS samples, "
    "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided "
    "FROM samples GROUP BY kind, sent_month ORDER BY sent_month DESC, samples DESC",
    "certificate-velocity-by-kind-year | Certificates issued by kind and year | SELECT "
    "kind, substr(issued_date, 1, 4) AS issued_year, COUNT(*) AS certificates, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY kind, issued_year ORDER BY issued_year DESC, kind",
    "machine-job-velocity-by-kind-month | Maintenance jobs by machine kind and month | SELECT "
    "m.kind, substr(mj.scheduled_date, 1, 7) AS scheduled_month, "
    "COUNT(mj.id) AS jobs, SUM(mj.downtime_minutes) AS downtime_minutes, "
    "SUM(mj.cost_cents) AS cost_cents "
    "FROM machines m JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY m.kind, scheduled_month ORDER BY scheduled_month DESC, jobs DESC",
    "meter-cost-velocity-by-kind-month | Meter cost by kind and reading month | SELECT "
    "um.kind, substr(mr.reading_date, 1, 7) AS reading_month, "
    "COUNT(mr.id) AS readings, dec_round(dec_sum(mr.consumption), 2) AS consumption, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind, reading_month ORDER BY reading_month DESC, cost_cents DESC",
)
