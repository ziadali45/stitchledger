"""Velocity, concentration and averages across buyers, lines and stock.

Declared SQL rows over the shared runner; money stays integer
cents and decimal aggregates use the exact dec_* functions.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

VELOCITY_REPORTS: tuple[Report, ...] = reports(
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
    "buyer-value-share | Buyer share of open order value | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents, "
    "SUM(po.quantity) AS pieces "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "WHERE po.status NOT IN ('closed', 'cancelled') "
    "GROUP BY b.code ORDER BY value_cents DESC, buyer",
    "defect-code-concentration | Defects concentrated by defect code | SELECT "
    "defect_code, severity, SUM(count) AS defects, "
    "COUNT(DISTINCT inspection_id) AS inspections "
    "FROM defect_records GROUP BY defect_code, severity "
    "ORDER BY defects DESC, defect_code",
    "inspection-result-share | Inspection results share by kind | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(defects_found) AS defects, "
    "SUM(sample_size) AS sampled FROM inspections "
    "GROUP BY kind, result ORDER BY kind, inspections DESC",
    "carton-size-concentration | Cartons concentrated by size mix | SELECT "
    "size_mix, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY size_mix ORDER BY pieces DESC, size_mix",
    "invoice-status-concentration | Invoices concentrated by status | SELECT "
    "status, COUNT(*) AS invoices, SUM(amount_cents) AS billed_cents, "
    "SUM(paid_cents) AS paid_cents FROM invoices "
    "GROUP BY status ORDER BY billed_cents DESC, status",
    "style-order-concentration | Orders concentrated by style | SELECT "
    "s.code AS style, s.category, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.code, s.category ORDER BY value_cents DESC, style",
    "roll-supplier-concentration | Fabric stock concentrated by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available_rolls "
    "FROM fabric_rolls GROUP BY supplier ORDER BY length_m COLLATE DEC DESC, supplier",
    "trim-value-concentration | Trim stock value concentrated by item | SELECT "
    "code, item_code, unit, quantity, unit_cost_cents, "
    "quantity * unit_cost_cents AS stock_value_cents, status "
    "FROM trim_stock WHERE status != 'exhausted' "
    "ORDER BY stock_value_cents DESC, code",
    "sample-decision-share | Sample decisions share by kind | SELECT "
    "kind, status, COUNT(*) AS samples, CAST(AVG(round_no) AS INTEGER) AS avg_round "
    "FROM samples GROUP BY kind, status ORDER BY kind, samples DESC",
    "certificate-kind-concentration | Certificates concentrated by kind | SELECT "
    "kind, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY kind ORDER BY expired DESC, certificates DESC, kind",
    "machine-kind-concentration | Machines concentrated by kind and status | SELECT "
    "kind, status, COUNT(*) AS machines FROM machines "
    "GROUP BY kind, status ORDER BY kind, machines DESC",
    "meter-kind-concentration | Meters and cost concentrated by kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, "
    "dec_round(dec_sum(mr.consumption), 2) AS consumption, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
    "average-order-size-by-buyer | Average order pieces and price by buyer | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, "
    "CAST(AVG(po.quantity) AS INTEGER) AS avg_pieces, "
    "CAST(AVG(po.unit_price_cents) AS INTEGER) AS avg_price_cents, "
    "MIN(po.quantity) AS smallest_order, MAX(po.quantity) AS largest_order "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "GROUP BY b.code ORDER BY avg_pieces DESC, buyer",
    "average-production-by-line | Average hourly production by line | SELECT "
    "sl.code AS line, COUNT(pe.id) AS entries, "
    "CAST(AVG(pe.produced) AS INTEGER) AS avg_produced, "
    "CAST(AVG(pe.defects) AS INTEGER) AS avg_defects, "
    "CAST(AVG(pe.operators_present) AS INTEGER) AS avg_operators "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code ORDER BY avg_produced DESC, line",
    "average-defects-by-kind | Average sample and defects by inspection kind | SELECT "
    "kind, COUNT(*) AS inspections, CAST(AVG(sample_size) AS INTEGER) AS avg_sample, "
    "CAST(AVG(defects_found) AS INTEGER) AS avg_defects, "
    "MAX(defects_found) AS worst_defects FROM inspections "
    "GROUP BY kind ORDER BY avg_defects DESC, kind",
    "average-carton-weight-by-colour | Average carton pieces by colour | SELECT "
    "colour, COUNT(*) AS cartons, CAST(AVG(quantity) AS INTEGER) AS avg_pieces, "
    "MIN(quantity) AS min_pieces, MAX(quantity) AS max_pieces "
    "FROM cartons GROUP BY colour ORDER BY avg_pieces DESC, colour",
    "average-invoice-by-buyer | Average invoice value by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS invoices, "
    "CAST(AVG(i.amount_cents) AS INTEGER) AS avg_invoice_cents, "
    "CAST(AVG(i.paid_cents) AS INTEGER) AS avg_paid_cents "
    "FROM buyers b JOIN invoices i ON i.buyer_id = b.id "
    "WHERE i.status != 'void' GROUP BY b.code ORDER BY avg_invoice_cents DESC, buyer",
    "average-price-by-category | Average order price by style category | SELECT "
    "s.category, COUNT(po.id) AS orders, "
    "CAST(AVG(po.unit_price_cents) AS INTEGER) AS avg_price_cents, "
    "MIN(po.unit_price_cents) AS min_price_cents, "
    "MAX(po.unit_price_cents) AS max_price_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category ORDER BY avg_price_cents DESC, s.category",
    "average-roll-length-by-supplier | Average roll length and points by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, CAST(AVG(points) AS INTEGER) AS avg_points, "
    "CAST(AVG(gsm) AS INTEGER) AS avg_gsm, "
    "CAST(AVG(width_cm) AS INTEGER) AS avg_width_cm "
    "FROM fabric_rolls GROUP BY supplier ORDER BY rolls DESC, supplier",
    "average-trim-cost-by-unit | Average trim unit cost by unit | SELECT "
    "unit, COUNT(*) AS items, CAST(AVG(unit_cost_cents) AS INTEGER) AS avg_cost_cents, "
    "MIN(unit_cost_cents) AS min_cost_cents, MAX(unit_cost_cents) AS max_cost_cents "
    "FROM trim_stock GROUP BY unit ORDER BY avg_cost_cents DESC, unit",
    "average-sample-rounds-by-kind | Average sample rounds by kind | SELECT "
    "kind, COUNT(*) AS samples, CAST(AVG(round_no) AS INTEGER) AS avg_round, "
    "MAX(round_no) AS max_round FROM samples "
    "GROUP BY kind ORDER BY avg_round DESC, kind",
    "average-certificate-life-by-kind | Average certificate life days by kind | SELECT "
    "kind, COUNT(*) AS certificates, "
    "CAST(AVG(julianday(expiry_date) - julianday(issued_date)) AS INTEGER) AS avg_life_days, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY kind ORDER BY avg_life_days DESC, kind",
    "average-downtime-by-machine-kind | Average downtime by machine kind | SELECT "
    "m.kind, COUNT(mj.id) AS jobs, "
    "CAST(AVG(mj.downtime_minutes) AS INTEGER) AS avg_downtime_minutes, "
    "CAST(AVG(mj.cost_cents) AS INTEGER) AS avg_cost_cents "
    "FROM machines m JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY m.kind ORDER BY avg_downtime_minutes DESC, m.kind",
    "average-meter-cost-by-kind | Average meter reading cost by kind | SELECT "
    "um.kind, COUNT(mr.id) AS readings, "
    "CAST(AVG(mr.cost_cents) AS INTEGER) AS avg_cost_cents, "
    "MAX(mr.cost_cents) AS max_cost_cents "
    "FROM utility_meters um JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY avg_cost_cents DESC, um.kind",
)
