"""Round-7 insight reports, third family: mixes, bands and shares.

Declared SQL rows over the shared runner: colour mix, hourly
defect rate, bundle bands, carton size mixes, buyer terms bands,
SMV bands, fabric width bands, trim cost bands, sample decision
share, certificate expiry years, maintenance cost share and
meter reading counts.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_THIRD_REPORTS: tuple[Report, ...] = reports(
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
)
