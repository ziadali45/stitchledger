"""Round-7 insight reports, eighth family: cross-entity joins.

Declared SQL rows over the shared runner: buyer-style matrix,
line-style output, inspection-order defects, carton-shipment
cover, invoice-shipment lag, style-fabric usage, roll-order
allocation, trim-style demand, sample-order lag, certificate-
buyer cover, machine-line downtime and meter-line cost -- join
groupings the earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_EIGHTH_REPORTS: tuple[Report, ...] = reports(
    "buyer-style-matrix | Orders and value by buyer and style | SELECT "
    "b.code AS buyer, s.code AS style, s.category, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "JOIN styles s ON s.id = po.style_id "
    "GROUP BY b.code, s.code, s.category ORDER BY value_cents DESC, buyer, style",
    "line-style-output | Production by line and style | SELECT "
    "sl.code AS line, s.code AS style, SUM(pe.produced) AS produced, "
    "SUM(pe.defects) AS defects, COUNT(DISTINCT pe.entry_date) AS production_days "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "JOIN purchase_orders po ON po.id = pe.po_id "
    "JOIN styles s ON s.id = po.style_id "
    "GROUP BY sl.code, s.code ORDER BY produced DESC, line, style",
    "inspection-order-defects | Defects by inspection kind and order | SELECT "
    "i.kind, po.code AS order_code, COUNT(i.id) AS inspections, "
    "SUM(i.defects_found) AS defects, SUM(i.sample_size) AS sampled "
    "FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
    "GROUP BY i.kind, po.code ORDER BY defects DESC, order_code",
    "carton-shipment-cover | Packed cartons against shipped quantity by order | SELECT "
    "po.code AS order_code, po.quantity AS order_pieces, "
    "COUNT(DISTINCT c.id) AS cartons, COALESCE(SUM(c.quantity), 0) AS packed_pieces, "
    "COALESCE(SUM(DISTINCT sh.quantity), 0) AS shipped_pieces "
    "FROM purchase_orders po LEFT JOIN cartons c ON c.po_id = po.id "
    "LEFT JOIN shipments sh ON sh.po_id = po.id "
    "GROUP BY po.code, po.quantity ORDER BY order_code",
    "invoice-shipment-lag | Invoice lag after shipment by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS invoices, "
    "CAST(AVG(julianday(i.issued_date) - julianday(sh.ship_date)) AS INTEGER) AS avg_lag_days, "
    "SUM(i.amount_cents) AS billed_cents "
    "FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
    "JOIN shipments sh ON sh.po_id = i.po_id "
    "GROUP BY b.code ORDER BY avg_lag_days DESC, buyer",
    "style-fabric-usage | Fabric consumption by style category | SELECT "
    "s.category, COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces FROM styles s "
    "LEFT JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category ORDER BY pieces DESC, s.category",
    "roll-order-allocation | Reserved fabric length by order | SELECT "
    "po.code AS order_code, COUNT(r.id) AS reservations, "
    "dec_round(dec_sum(fr.length_m), 1) AS reserved_length_m, "
    "SUM(CASE WHEN r.status = 'active' THEN 1 ELSE 0 END) AS active_reservations "
    "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
    "JOIN fabric_rolls fr ON fr.id = r.roll_id "
    "GROUP BY po.code ORDER BY reserved_length_m COLLATE DEC DESC, order_code",
    "trim-demand-by-unit-status | Trim demand value by unit and status | SELECT "
    "unit, status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY unit, status ORDER BY stock_value_cents DESC",
    "sample-order-lag | Sample decision lag by style category | SELECT "
    "s.category, COUNT(sm.id) AS samples, "
    "CAST(AVG(julianday(sm.decision_date) - julianday(sm.sent_date)) AS INTEGER) AS avg_lag_days, "
    "SUM(CASE WHEN sm.decision_date = '' THEN 1 ELSE 0 END) AS undecided "
    "FROM samples sm JOIN styles s ON s.id = sm.style_id "
    "GROUP BY s.category ORDER BY avg_lag_days DESC, s.category",
    "certificate-buyer-cover | Certificates by kind with expiry cover | SELECT "
    "kind, issuer, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date >= :as_of THEN 1 ELSE 0 END) AS in_date, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY kind, issuer ORDER BY expired DESC, kind, issuer",
    "machine-line-downtime | Downtime by line and machine kind | SELECT "
    "COALESCE(sl.code, 'unassigned') AS line, m.kind, "
    "COUNT(DISTINCT m.id) AS machines, "
    "COALESCE(SUM(mj.downtime_minutes), 0) AS downtime_minutes, "
    "COALESCE(SUM(mj.cost_cents), 0) AS cost_cents "
    "FROM machines m LEFT JOIN sewing_lines sl ON sl.id = m.line_id "
    "LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY line, m.kind ORDER BY downtime_minutes DESC, line",
    "meter-reading-extremes-by-kind | Meter reading extremes by kind | SELECT "
    "um.kind, COUNT(mr.id) AS readings, "
    "dec_round(dec_max(mr.consumption), 2) AS max_consumption, "
    "dec_round(dec_min(mr.consumption), 2) AS min_consumption, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
)
