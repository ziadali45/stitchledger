"""Structure reports: mixes, cross-entity joins, status pipelines and bands.

Declared SQL rows over the shared runner; money stays integer
cents and decimal aggregates use the exact dec_* functions.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import (
    OPEN_ORDER_FILTER,
    PRODUCTION_LINE_FROM,
    STYLE_ORDER_FROM,
    Report,
    reports,
)
from stitchledger.sql_fragments import declared_sql

STRUCTURE_REPORTS: tuple[Report, ...] = reports(
    "po-colour-mix-open | Open order pieces by colour | SELECT "
    "pl.colour, COUNT(DISTINCT pl.po_id) AS orders, SUM(pl.quantity) AS pieces "
    "FROM po_lines pl JOIN purchase_orders po ON po.id = pl.po_id "
    + OPEN_ORDER_FILTER
    + "GROUP BY pl.colour ORDER BY pieces DESC, pl.colour",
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
    + rt.GROSS_KG_SUM
    + "FROM cartons GROUP BY size_mix ORDER BY cartons DESC, size_mix",
    "invoice-terms-band-by-buyer | Buyer count and open value by payment terms band | SELECT "
    "b.currency, "
    "CASE WHEN b.payment_terms_days <= 30 THEN '30_or_less' "
    "WHEN b.payment_terms_days <= 60 THEN '31_to_60' "
    "WHEN b.payment_terms_days <= 90 THEN '61_to_90' ELSE 'over_90' END AS terms_band, "
    "COUNT(DISTINCT b.id) AS buyers, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS order_value_cents "
    "FROM buyers b LEFT JOIN purchase_orders po ON po.buyer_id = b.id "
    "AND po.status NOT IN ('closed', 'cancelled') "
    "GROUP BY b.currency, terms_band ORDER BY order_value_cents DESC",
    "style-smv-band-open-orders | Open orders by style SMV band | SELECT "
    "CASE WHEN s.smv_minutes COLLATE DEC < '10' THEN 'under_10' "
    "WHEN s.smv_minutes COLLATE DEC < '20' THEN '10_to_20' "
    "WHEN s.smv_minutes COLLATE DEC < '30' THEN '20_to_30' ELSE '30_plus' END AS smv_band, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces "
    + STYLE_ORDER_FROM
    + OPEN_ORDER_FILTER
    + "GROUP BY smv_band ORDER BY pieces DESC",
    "fabric-width-band-stock | Fabric rolls and metres by width band | SELECT "
    "CASE WHEN width_cm < 150 THEN 'under_150' WHEN width_cm < 180 THEN '150_to_180' "
    "WHEN width_cm < 210 THEN '180_to_210' ELSE '210_plus' END AS width_band, "
    + rt.ROLL_COUNT_LENGTH
    + rt.LIVE_ROLL_FROM
    + "GROUP BY width_band ORDER BY length_m COLLATE DEC DESC",
    "trim-unit-cost-band-stock | Trim stock value by unit cost band | SELECT "
    "CASE WHEN unit_cost_cents < 10 THEN 'under_10c' "
    "WHEN unit_cost_cents < 50 THEN '10_to_50c' "
    "WHEN unit_cost_cents < 200 THEN '50_to_200c' ELSE '200c_plus' END AS cost_band, "
    "COUNT(*) AS items, SUM(quantity) AS quantity, "
    + rt.STOCK_VALUE_SUM
    + rt.TRIM_STOCK_FROM
    + "GROUP BY cost_band ORDER BY stock_value_cents DESC",
    "sample-decision-share-by-kind | Decided share of samples by kind | SELECT "
    "kind, COUNT(*) AS samples, "
    "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided, "
    "dec_avg(round_no) AS avg_round "
    "FROM samples GROUP BY kind ORDER BY samples DESC, kind",
    "certificate-expiry-year | Certificates by expiry year and kind | SELECT "
    "substr(expiry_date, 1, 4) AS expiry_year, kind, COUNT(*) AS certificates "
    "FROM certificates GROUP BY expiry_year, kind ORDER BY expiry_year, kind",
    "maintenance-cost-share-by-machine | "
    "Maintenance cost and downtime by machine | SELECT "
    + rt.MACHINE_JOB_COUNT
    + "SUM(mj.downtime_minutes) AS downtime_minutes, SUM(mj.cost_cents) AS cost_cents "
    + rt.MACHINE_MAINTENANCE_LEFT_FROM
    + "GROUP BY m.code, m.kind ORDER BY cost_cents DESC, machine",
    "meter-reading-count-by-kind | Meter readings and cost by meter kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, COUNT(mr.id) AS readings, "
    + rt.METER_COST_SUM
    + rt.METER_READING_LEFT_FROM
    + rt.METER_KIND_GROUP,
    "buyer-style-matrix | Orders and value by buyer and style | SELECT "
    "b.code AS buyer, s.code AS style, s.category, COUNT(po.id) AS orders, "
    "SUM(po.quantity) AS pieces, "
    + rt.ORDER_VALUE_SUM
    + rt.BUYER_ORDER_FROM
    + rt.STYLE_JOIN
    + "GROUP BY b.code, s.code, s.category ORDER BY value_cents DESC, buyer, style",
    "line-style-output | Production by line and style | SELECT "
    "sl.code AS line, s.code AS style, SUM(pe.produced) AS produced, "
    "SUM(pe.defects) AS defects, COUNT(DISTINCT pe.entry_date) "
    "AS production_days "
    + PRODUCTION_LINE_FROM
    + "JOIN purchase_orders po ON po.id = pe.po_id "
    + rt.STYLE_JOIN
    + "GROUP BY sl.code, s.code ORDER BY produced DESC, line, style",
    "inspection-order-defects | Defects by inspection kind and order | SELECT "
    "i.kind, po.code AS order_code, COUNT(i.id) AS inspections, "
    "SUM(i.defects_found) AS defects, SUM(i.sample_size) AS sampled "
    + rt.INSPECTION_ORDER_FROM
    + "GROUP BY i.kind, po.code ORDER BY defects DESC, order_code",
    # Cartons and shipments pre-aggregate per order: joining both
    # children cross-multiplies packed and shipped pieces.
    "carton-shipment-cover | Packed cartons against shipped quantity by order | SELECT "
    "po.code AS order_code, po.quantity AS order_pieces, "
    "COALESCE(c.cartons, 0) AS cartons, COALESCE(c.packed_pieces, 0) AS packed_pieces, "
    "COALESCE(sh.shipped_pieces, 0) AS shipped_pieces FROM purchase_orders po "
    "LEFT JOIN (SELECT po_id, COUNT(*) AS cartons, SUM(quantity) AS packed_pieces "
    "FROM cartons GROUP BY po_id) c ON c.po_id = po.id "
    "LEFT JOIN (SELECT po_id, SUM(quantity) AS shipped_pieces FROM shipments "
    "GROUP BY po_id) sh ON sh.po_id = po.id ORDER BY order_code",
    # Shipments pre-aggregate to the latest ship date per order:
    # joining every shipment repeats each invoice and its amount.
    declared_sql(
        "invoice-shipment-lag | Invoice lag after shipment by buyer | SELECT "
        "b.code AS buyer, COUNT(i.id) AS invoices, "
        "dec_avg(julianday(i.issued_date) - julianday(sh.ship_date)) AS avg_lag_days, "
        "SUM(i.amount_cents) AS billed_cents ",
        rt.INVOICE_BUYER_FROM,
        "JOIN (SELECT po_id, MAX(ship_date) AS ship_date FROM shipments GROUP BY po_id) sh "
        "ON sh.po_id = i.po_id GROUP BY b.code ORDER BY avg_lag_days DESC, buyer",
    ),
    declared_sql(
        "style-fabric-usage | Fabric consumption by style category | SELECT ",
        rt.STYLE_CATEGORY_COUNT,
        "SUM(po.quantity) AS pieces FROM styles s "
        "LEFT JOIN purchase_orders po ON po.style_id = s.id "
        "GROUP BY s.category ORDER BY pieces DESC, s.category",
    ),
    # Distinct reserved rolls pre-aggregate per order: a roll held
    # by two reservations for one order counts its length once.
    declared_sql(
        "roll-order-allocation | Reserved fabric length by order | SELECT "
        "po.code AS order_code, COUNT(r.id) AS reservations, "
        "dec_round(COALESCE(rl.reserved_length_m, '0'), 1) AS reserved_length_m, "
        "SUM(CASE WHEN r.status = 'active' THEN 1 ELSE 0 END) AS active_reservations ",
        rt.RESERVATION_ORDER_FROM,
        "LEFT JOIN (SELECT po_id, dec_sum(length_m) AS reserved_length_m FROM "
        "(SELECT DISTINCT r2.po_id, fr.id, fr.length_m FROM reservations r2 "
        "JOIN fabric_rolls fr ON fr.id = r2.roll_id) GROUP BY po_id) rl ON rl.po_id = po.id "
        "GROUP BY po.code ORDER BY reserved_length_m COLLATE DEC DESC, order_code",
    ),
    "trim-demand-by-unit-status | Trim demand value by unit and status | SELECT "
    "unit, status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    + rt.STOCK_VALUE_SUM
    + "FROM trim_stock GROUP BY unit, status ORDER BY stock_value_cents DESC",
    "sample-order-lag | Sample decision lag by style category | SELECT "
    "s.category, COUNT(sm.id) AS samples, "
    "dec_avg(julianday(sm.decision_date) - julianday(sm.sent_date)) AS avg_lag_days, "
    "SUM(CASE WHEN sm.decision_date = '' THEN 1 ELSE 0 END) AS undecided "
    "FROM samples sm JOIN styles s ON s.id = sm.style_id "
    "GROUP BY s.category ORDER BY avg_lag_days DESC, s.category",
    "certificate-buyer-cover | Certificates by kind with expiry cover | SELECT "
    "kind, issuer, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date >= :as_of THEN 1 ELSE 0 END) AS in_date, "
    + rt.CERT_EXPIRED_SUM
    + "FROM certificates GROUP BY kind, issuer ORDER BY expired DESC, kind, issuer",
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
    + rt.METER_COST_SUM
    + rt.METER_READING_FROM
    + rt.METER_KIND_GROUP,
    "order-status-pipeline | Orders and value by status pipeline stage | SELECT b.currency, "
    "po.status, COUNT(*) AS orders, SUM(po.quantity) AS pieces, "
    + rt.ORDER_VALUE_SUM_COMMA
    + "MIN(po.ship_date) AS earliest_ship, MAX(po.ship_date) AS latest_ship "
    "FROM purchase_orders po JOIN buyers b ON b.id=po.buyer_id GROUP BY b.currency, po.status "
    "ORDER BY value_cents DESC, po.status",
    "production-line-status-mix | Sewing lines by status with operators | SELECT "
    "sl.status, COUNT(DISTINCT sl.id) AS lines, "
    "COUNT(DISTINCT lo.operator_code) AS operators "
    "FROM sewing_lines sl LEFT JOIN line_operators lo ON lo.line_id = sl.id "
    "GROUP BY sl.status ORDER BY lines DESC, sl.status",
    "inspection-kind-result-flow | Inspections by kind and result flow | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(sample_size) AS sampled, "
    + rt.DEFECT_SUM_FROM
    + "GROUP BY kind, result ORDER BY kind, inspections DESC",
    "carton-status-flow | Cartons by status with "
    "pieces and weight | SELECT "
    + rt.CARTON_STATUS_PIECES
    + rt.GROSS_KG_SUM
    + "FROM cartons GROUP BY status ORDER BY pieces DESC, status",
    "invoice-status-flow | Invoices by status with billed and paid | SELECT b.currency, "
    "i.status, COUNT(*) AS invoices, SUM(i.amount_cents) AS billed_cents, "
    "SUM(i.paid_cents) AS paid_cents, "
    + rt.OUTSTANDING_SUM
    + "FROM invoices i JOIN buyers b ON b.id=i.buyer_id GROUP BY b.currency, i.status ORDER BY "
    "billed_cents DESC, i.status",
    "style-category-status-mix | Styles "
    "by category with order cover | SELECT "
    + rt.STYLE_CATEGORY_COUNT
    + "COALESCE(SUM(po.quantity), 0) AS pieces "
    + rt.STYLE_ORDER_LEFT_FROM
    + "GROUP BY s.category ORDER BY pieces DESC, s.category",
    "roll-status-flow | Fabric rolls by status with length | SELECT "
    "status, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "dec_avg(points) AS avg_points "
    "FROM fabric_rolls GROUP BY status ORDER BY length_m COLLATE DEC DESC, status",
    "trim-status-flow | Trim stock by status with value | SELECT "
    "status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    + rt.STOCK_VALUE_SUM
    + "FROM trim_stock GROUP BY status ORDER BY stock_value_cents DESC, status",
    "sample-status-flow | Samples by status and kind | SELECT "
    "status, kind, COUNT(*) AS samples, dec_avg(round_no) AS avg_round "
    "FROM samples GROUP BY status, kind ORDER BY status, samples DESC",
    "certificate-kind-status-mix | Certificates by kind with in-date cover | SELECT "
    + rt.CERT_KIND_COUNT
    + "SUM(CASE WHEN expiry_date >= :as_of THEN 1 ELSE 0 END) AS in_date, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    + rt.CERT_NEXT_EXPIRY
    + "GROUP BY kind ORDER BY expired DESC, kind",
    "machine-status-flow | Machines by status and kind | SELECT "
    "status, kind, COUNT(*) AS machines FROM machines "
    "GROUP BY status, kind ORDER BY status, machines DESC",
    "maintenance-status-flow | Maintenance jobs by status with downtime | SELECT "
    "status, COUNT(*) AS jobs, SUM(downtime_minutes) AS downtime_minutes, "
    + rt.MAINTENANCE_COST_SUM
    + "GROUP BY status ORDER BY jobs DESC, status",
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
    "invoice-value-bands | Invoices by value band | SELECT b.currency, "
    "CASE WHEN i.amount_cents < 100000 THEN 'under_1000' "
    "WHEN i.amount_cents < 500000 THEN '1000_to_5000' "
    "WHEN i.amount_cents < 2000000 THEN '5000_to_20000' ELSE '20000_plus' END AS value_band, "
    "COUNT(*) AS invoices, SUM(i.amount_cents) AS billed_cents, "
    "SUM(i.paid_cents) AS paid_cents FROM invoices i JOIN buyers b ON b.id=i.buyer_id WHERE "
    "i.status != 'void' "
    "GROUP BY b.currency, value_band ORDER BY billed_cents DESC",
    "price-bands-by-category | Orders by unit-price band and category | SELECT "
    "s.category, CASE WHEN po.unit_price_cents < 300 THEN 'under_3' "
    "WHEN po.unit_price_cents < 700 THEN '3_to_7' "
    "WHEN po.unit_price_cents < 1500 THEN '7_to_15' ELSE '15_plus' END AS price_band, "
    "COUNT(po.id) AS orders, SUM(po.quantity) AS pieces "
    + STYLE_ORDER_FROM
    + "GROUP BY s.category, price_band ORDER BY pieces DESC",
    "roll-length-bands | Fabric rolls by length band | SELECT "
    "CASE WHEN length_m COLLATE DEC < '50' THEN 'under_50m' "
    "WHEN length_m COLLATE DEC < '100' THEN '50_to_100m' "
    "WHEN length_m COLLATE DEC < '200' THEN '100_to_200m' ELSE '200m_plus' END AS length_band, "
    + rt.ROLL_COUNT_LENGTH
    + "FROM fabric_rolls GROUP BY length_band ORDER BY length_m COLLATE DEC DESC",
    "trim-quantity-bands | Trim items by quantity band | SELECT "
    "CASE WHEN quantity = 0 THEN 'zero' WHEN quantity < 100 THEN '1_to_99' "
    "WHEN quantity < 1000 THEN '100_to_999' ELSE '1000_plus' END AS quantity_band, "
    "COUNT(*) AS items, SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY quantity_band ORDER BY stock_value_cents DESC",
    "sample-round-bands | Samples by round-number band | SELECT "
    "CASE WHEN round_no = 1 THEN 'round_1' WHEN round_no = 2 THEN 'round_2' "
    "WHEN round_no = 3 THEN 'round_3' ELSE 'round_4_plus' END AS round_band, "
    "COUNT(*) AS samples, "
    + rt.DECIDED_SUM
    + "FROM samples GROUP BY round_band ORDER BY samples DESC",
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
    + rt.METER_COST_SUM
    + rt.METER_READING_FROM
    + "GROUP BY um.kind, cost_band ORDER BY cost_cents DESC",
)
