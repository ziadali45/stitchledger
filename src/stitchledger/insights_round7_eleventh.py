"""Round-7 insight reports, eleventh family: averages and spreads.

Declared SQL rows over the shared runner: average order size by
buyer, average production by line, average defects by kind,
average carton weight by colour, average invoice by buyer,
average price by category, average roll length by supplier,
average trim cost by unit, average sample rounds by kind,
average certificate life by kind, average downtime by machine
kind and average meter cost by kind -- average groupings the
earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_ELEVENTH_REPORTS: tuple[Report, ...] = reports(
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
