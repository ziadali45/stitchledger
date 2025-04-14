"""Round-7 insight reports, fourth family: ageing and concentration.

Declared SQL rows over the shared runner: order ageing by buyer,
production by line-month, defect share by severity-month, carton
status ageing, invoice paid share by buyer, style target-cost
gap, roll points band, trim expiry of cover, sample kind ageing,
certificate issuer horizon, machine age band downtime and meter
consumption share.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_FOURTH_REPORTS: tuple[Report, ...] = reports(
    "order-ageing-by-buyer | Open order age and value by buyer | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents, "
    "MAX(CAST(julianday(:as_of) - julianday(po.order_date) AS INTEGER)) AS oldest_days "
    "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "GROUP BY b.code ORDER BY oldest_days DESC, buyer",
    "production-by-line-month | Produced and defects by line and month | SELECT "
    "sl.code AS line, substr(pe.entry_date, 1, 7) AS month, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
    "COUNT(DISTINCT pe.entry_date) AS production_days "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code, month ORDER BY month DESC, produced DESC",
    "defect-share-by-severity-month | Defects by severity and inspection month | SELECT "
    "substr(i.inspected_date, 1, 7) AS month, d.severity, SUM(d.count) AS defects, "
    "COUNT(DISTINCT i.id) AS inspections "
    "FROM defect_records d JOIN inspections i ON i.id = d.inspection_id "
    "WHERE i.inspected_date != '' GROUP BY month, d.severity "
    "ORDER BY month DESC, defects DESC",
    "carton-status-ageing | Cartons and pieces by status with oldest age | SELECT "
    "status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "MAX(CAST(julianday(:as_of) - julianday(date(created_at)) AS INTEGER)) AS oldest_days "
    "FROM cartons GROUP BY status ORDER BY oldest_days DESC, status",
    "invoice-paid-share-by-buyer | Invoiced and paid share by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS invoices, SUM(i.amount_cents) AS billed_cents, "
    "SUM(i.paid_cents) AS paid_cents, "
    "SUM(i.amount_cents - i.paid_cents) AS outstanding_cents "
    "FROM buyers b JOIN invoices i ON i.buyer_id = b.id "
    "WHERE i.status != 'void' GROUP BY b.code "
    "ORDER BY outstanding_cents DESC, buyer",
    "style-target-cost-gap | Styles by target cost against open order price | SELECT "
    "s.code AS style, s.category, s.target_cost_cents, COUNT(po.id) AS orders, "
    "CAST(AVG(po.unit_price_cents) AS INTEGER) AS avg_price_cents "
    "FROM styles s LEFT JOIN purchase_orders po ON po.style_id = s.id "
    "GROUP BY s.code, s.category, s.target_cost_cents "
    "ORDER BY orders DESC, style",
    "roll-points-band-stock | Fabric rolls by four-point score band | SELECT "
    "CASE WHEN points < 20 THEN 'under_20' WHEN points < 40 THEN '20_to_40' "
    "WHEN points < 60 THEN '40_to_60' ELSE '60_plus' END AS points_band, "
    "COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted') "
    "GROUP BY points_band ORDER BY length_m COLLATE DEC DESC",
    "trim-cover-status-mix | Trim items and value by status and unit | SELECT "
    "status, unit, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY status, unit ORDER BY stock_value_cents DESC",
    "sample-ageing-by-kind-status | Samples by kind and status with oldest age | SELECT "
    "kind, status, COUNT(*) AS samples, "
    "MAX(CAST(julianday(:as_of) - julianday(sent_date) AS INTEGER)) AS oldest_days, "
    "CAST(AVG(round_no) AS INTEGER) AS avg_round "
    "FROM samples GROUP BY kind, status ORDER BY oldest_days DESC, kind",
    "certificate-issuer-horizon | Certificates expiring by issuer horizon | SELECT "
    "issuer, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired, "
    "SUM(CASE WHEN expiry_date >= :as_of "
    "AND expiry_date <= date(:as_of, '+180 days') THEN 1 ELSE 0 END) AS expiring_180d, "
    "MIN(expiry_date) AS next_expiry FROM certificates "
    "GROUP BY issuer ORDER BY expired DESC, expiring_180d DESC, issuer",
    "machine-age-band-downtime | Machines and downtime by age band | SELECT "
    "CASE WHEN CAST(julianday(:as_of) - julianday(m.installed_date) AS INTEGER) < 365 "
    "THEN 'under_1y' "
    "WHEN CAST(julianday(:as_of) - julianday(m.installed_date) AS INTEGER) < 1825 "
    "THEN '1_to_5y' ELSE 'over_5y' END AS age_band, "
    "COUNT(DISTINCT m.id) AS machines, "
    "COALESCE(SUM(mj.downtime_minutes), 0) AS downtime_minutes "
    "FROM machines m LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY age_band ORDER BY downtime_minutes DESC",
    "meter-consumption-share-by-kind | Meter consumption and cost share by kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, "
    "dec_round(dec_sum(mr.consumption), 2) AS consumption, "
    "SUM(mr.cost_cents) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
)
