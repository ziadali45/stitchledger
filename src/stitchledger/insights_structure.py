"""Structure reports: mixes, cross-entity joins, status pipelines and bands.

Declared SQL rows over the shared runner; money stays integer
cents and decimal aggregates use the exact dec_* functions.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

STRUCTURE_REPORTS: tuple[Report, ...] = reports(
    "po-colour-mix-open | Open order pieces by colour | SELECT "
    "pl.colour, COUNT(DISTINCT pl.po_id) AS orders, SUM(pl.quantity) AS pieces "
    "FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "GROUP BY pl.colour ORDER BY pieces DESC, pl.colour",
    "production-defect-rate-by-hour | Defects per hundred produced by hour | SELECT "
    "hour, COUNT(*) AS entries, SUM(produced) AS produced, SUM(defects) AS defects "
    "FROM production_entries GROUP BY hour ORDER BY hour",
    "bundle-quantity-band-by-stage | Open bundles by quantity band and stage | SELECT "
    "stage, CASE WHEN quantity < 25 THEN 'under_25' WHEN quantity < 50 THEN '25_to_50' "
    "WHEN quantity < 100 THEN '50_to_100' ELSE '100_plus' END AS band, "
    "COUNT(*) AS bundles, SUM(quantity) AS pieces FROM bundles "
    "WHERE status = 'open' GROUP BY stage, band ORDER BY stage, pieces DESC",
    "carton-size-mix-frequency | Cartons by declared size mix | SELECT "
    "size_mix, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY size_mix ORDER BY cartons DESC, size_mix",
    "invoice-terms-band-by-buyer | Buyer count and open value by payment terms band | SELECT "
    "CASE WHEN b.payment_terms_days <= 30 THEN '30_or_less' "
    "WHEN b.payment_terms_days <= 60 THEN '31_to_60' "
    "WHEN b.payment_terms_days <= 90 THEN '61_to_90' ELSE 'over_90' END AS terms_band, "
    "COUNT(DISTINCT b.id) AS buyers, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS order_value_cents "
    "FROM buyers b LEFT JOIN purchase_orders po ON po.buyer_id = b.id "
    "AND po.status NOT IN ('closed', 'cancelled') "
    "GROUP BY terms_band ORDER BY order_value_cents DESC",
    "style-smv-band-open-orders | Open orders by style SMV band | SELECT "
    "CASE WHEN s.smv_minutes COLLATE DEC < '10' THEN 'under_10' "
    "WHEN s.smv_minutes COLLATE DEC < '20' THEN '10_to_20' "
    "WHEN s.smv_minutes COLLATE DEC < '30' THEN '20_to_30' ELSE '30_plus' END AS smv_band, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "GROUP BY smv_band ORDER BY pieces DESC",
    "fabric-width-band-stock | Fabric rolls and metres by width band | SELECT "
    "CASE WHEN width_cm < 150 THEN 'under_150' WHEN width_cm < 180 THEN '150_to_180' "
    "WHEN width_cm < 210 THEN '180_to_210' ELSE '210_plus' END AS width_band, "
    "COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted') "
    "GROUP BY width_band ORDER BY length_m COLLATE DEC DESC",
    "trim-unit-cost-band-stock | Trim stock value by unit cost band | SELECT "
    "CASE WHEN unit_cost_cents < 10 THEN 'under_10c' "
    "WHEN unit_cost_cents < 50 THEN '10_to_50c' "
    "WHEN unit_cost_cents < 200 THEN '50_to_200c' ELSE '200c_plus' END AS cost_band, "
    "COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock WHERE status != 'exhausted' "
    "GROUP BY cost_band ORDER BY stock_value_cents DESC",
    "sample-decision-share-by-kind | Decided share of samples by kind | SELECT "
    "kind, COUNT(*) AS samples, "
    "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided, "
    "CAST(AVG(round_no) AS INTEGER) AS avg_round "
    "FROM samples GROUP BY kind ORDER BY samples DESC, kind",
    "certificate-expiry-year | Certificates by expiry year and kind | SELECT "
    "substr(expiry_date, 1, 4) AS expiry_year, kind, COUNT(*) AS certificates "
    "FROM certificates GROUP BY expiry_year, kind ORDER BY expiry_year, kind",
    "maintenance-cost-share-by-machine | Maintenance cost and downtime by machine | SELECT "
    "m.code AS machine, m.kind, COUNT(mj.id) AS jobs, "
    "SUM(mj.downtime_minutes) AS downtime_minutes, SUM(mj.cost_cents) AS cost_cents "
    "FROM machines m LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY m.code, m.kind ORDER BY cost_cents DESC, machine",
    "meter-reading-count-by-kind | Meter readings and cost by meter kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, COUNT(mr.id) AS readings, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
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
    "order-quantity-bands | Orders by quantity band | SELECT "
    "CASE WHEN quantity < 500 THEN 'under_500' WHEN quantity < 1000 THEN '500_to_1000' "
    "WHEN quantity < 5000 THEN '1000_to_5000' ELSE '5000_plus' END AS quantity_band, "
    "COUNT(*) AS orders, SUM(quantity) AS pieces, "
    "SUM(quantity * unit_price_cents) AS value_cents "
    "FROM purchase_orders GROUP BY quantity_band ORDER BY pieces DESC",
    "production-hour-bands | Production by hour-of-day band | SELECT "
    "CASE WHEN hour < 8 THEN 'early' WHEN hour < 12 THEN 'morning' "
    "WHEN hour < 16 THEN 'afternoon' ELSE 'evening' END AS hour_band, "
    "SUM(produced) AS produced, SUM(defects) AS defects, COUNT(*) AS entries "
    "FROM production_entries GROUP BY hour_band ORDER BY produced DESC",
    "defect-count-bands | Inspections by defects-found band | SELECT "
    "CASE WHEN defects_found = 0 THEN 'zero' WHEN defects_found < 5 THEN '1_to_4' "
    "WHEN defects_found < 15 THEN '5_to_14' ELSE '15_plus' END AS defect_band, "
    "COUNT(*) AS inspections, SUM(sample_size) AS sampled "
    "FROM inspections GROUP BY defect_band ORDER BY inspections DESC",
    "carton-quantity-bands | Cartons by pieces-per-carton band | SELECT "
    "CASE WHEN quantity < 20 THEN 'under_20' WHEN quantity < 50 THEN '20_to_50' "
    "WHEN quantity < 100 THEN '50_to_100' ELSE '100_plus' END AS quantity_band, "
    "COUNT(*) AS cartons, SUM(quantity) AS pieces "
    "FROM cartons GROUP BY quantity_band ORDER BY pieces DESC",
    "invoice-value-bands | Invoices by value band | SELECT "
    "CASE WHEN amount_cents < 100000 THEN 'under_1000' "
    "WHEN amount_cents < 500000 THEN '1000_to_5000' "
    "WHEN amount_cents < 2000000 THEN '5000_to_20000' ELSE '20000_plus' END AS value_band, "
    "COUNT(*) AS invoices, SUM(amount_cents) AS billed_cents, "
    "SUM(paid_cents) AS paid_cents FROM invoices WHERE status != 'void' "
    "GROUP BY value_band ORDER BY billed_cents DESC",
    "price-bands-by-category | Orders by unit-price band and category | SELECT "
    "s.category, CASE WHEN po.unit_price_cents < 300 THEN 'under_3' "
    "WHEN po.unit_price_cents < 700 THEN '3_to_7' "
    "WHEN po.unit_price_cents < 1500 THEN '7_to_15' ELSE '15_plus' END AS price_band, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.category, price_band ORDER BY pieces DESC",
    "roll-length-bands | Fabric rolls by length band | SELECT "
    "CASE WHEN length_m COLLATE DEC < '50' THEN 'under_50m' "
    "WHEN length_m COLLATE DEC < '100' THEN '50_to_100m' "
    "WHEN length_m COLLATE DEC < '200' THEN '100_to_200m' ELSE '200m_plus' END AS length_band, "
    "COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls GROUP BY length_band ORDER BY length_m COLLATE DEC DESC",
    "trim-quantity-bands | Trim items by quantity band | SELECT "
    "CASE WHEN quantity = 0 THEN 'zero' WHEN quantity < 100 THEN '1_to_99' "
    "WHEN quantity < 1000 THEN '100_to_999' ELSE '1000_plus' END AS quantity_band, "
    "COUNT(*) AS items, SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY quantity_band ORDER BY stock_value_cents DESC",
    "sample-round-bands | Samples by round-number band | SELECT "
    "CASE WHEN round_no = 1 THEN 'round_1' WHEN round_no = 2 THEN 'round_2' "
    "WHEN round_no = 3 THEN 'round_3' ELSE 'round_4_plus' END AS round_band, "
    "COUNT(*) AS samples, "
    "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided "
    "FROM samples GROUP BY round_band ORDER BY samples DESC",
    "certificate-life-bands | Certificates by remaining-life band | SELECT "
    "CASE WHEN expiry_date < :as_of THEN 'expired' "
    "WHEN expiry_date <= date(:as_of, '+90 days') THEN 'under_90d' "
    "WHEN expiry_date <= date(:as_of, '+365 days') THEN '90_to_365d' "
    "ELSE 'over_365d' END AS life_band, COUNT(*) AS certificates "
    "FROM certificates GROUP BY life_band ORDER BY certificates DESC",
    "downtime-bands | Maintenance jobs by downtime band | SELECT "
    "CASE WHEN downtime_minutes = 0 THEN 'zero' "
    "WHEN downtime_minutes < 60 THEN 'under_1h' "
    "WHEN downtime_minutes < 240 THEN '1_to_4h' ELSE '4h_plus' END AS downtime_band, "
    "COUNT(*) AS jobs, SUM(cost_cents) AS cost_cents "
    "FROM maintenance_jobs GROUP BY downtime_band ORDER BY jobs DESC",
    "meter-cost-bands | Meter readings by cost band and kind | SELECT "
    "um.kind, CASE WHEN mr.cost_cents < 10000 THEN 'under_100' "
    "WHEN mr.cost_cents < 50000 THEN '100_to_500' "
    "ELSE '500_plus' END AS cost_band, COUNT(mr.id) AS readings, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind, cost_band ORDER BY cost_cents DESC",
)
