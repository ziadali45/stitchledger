"""Round-7 insight reports, twelfth family: ranges and bands.

Declared SQL rows over the shared runner: order quantity bands,
production hour bands, defect count bands, carton quantity
bands, invoice value bands, price bands by category, roll
length bands, trim quantity bands, sample round bands,
certificate life bands, downtime bands and meter cost bands --
band groupings the earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_TWELFTH_REPORTS: tuple[Report, ...] = reports(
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
