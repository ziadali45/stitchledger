"""Ageing and extremes: oldest, largest and soonest across the factory.

Declared SQL rows over the shared runner; money stays integer
cents and decimal aggregates use the exact dec_* functions.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

AGEING_REPORTS: tuple[Report, ...] = reports(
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
    "largest-open-orders | Largest open orders by value | SELECT "
    "po.code AS order_code, b.code AS buyer, s.code AS style, po.quantity, "
    "po.quantity * po.unit_price_cents AS value_cents, po.ship_date, po.status "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "JOIN styles s ON s.id = po.style_id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "ORDER BY value_cents DESC, order_code LIMIT 50",
    "worst-defect-inspections | Inspections with most defects found | SELECT "
    "i.code AS inspection, i.kind, i.result, i.sample_size, i.defects_found, "
    "i.inspected_date, po.code AS order_code "
    "FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
    "ORDER BY i.defects_found DESC, inspection LIMIT 50",
    "slowest-sample-decisions | Samples with longest decision lag | SELECT "
    "code, kind, status, sent_date, decision_date, round_no, "
    "CAST(julianday(decision_date) - julianday(sent_date) AS INTEGER) AS lag_days "
    "FROM samples WHERE decision_date != '' "
    "ORDER BY lag_days DESC, code LIMIT 50",
    "heaviest-cartons | Heaviest cartons by gross weight | SELECT "
    "code, colour, size_mix, quantity, gross_weight_kg, status "
    "FROM cartons ORDER BY gross_weight_kg COLLATE DEC DESC, code LIMIT 50",
    "largest-outstanding-invoices | Largest outstanding invoices | SELECT "
    "i.code AS invoice, b.code AS buyer, i.amount_cents, i.paid_cents, "
    "i.amount_cents - i.paid_cents AS outstanding_cents, i.due_date, i.status "
    "FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
    "WHERE i.status NOT IN ('paid', 'void') "
    "ORDER BY outstanding_cents DESC, invoice LIMIT 50",
    "highest-value-styles | Styles by open order value | SELECT "
    "s.code AS style, s.category, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
    "WHERE po.status NOT IN ('closed', 'cancelled') "
    "GROUP BY s.code, s.category ORDER BY value_cents DESC, style LIMIT 50",
    "longest-available-rolls | Longest available fabric rolls | SELECT "
    "code, fabric_code, colour, length_m, width_cm, gsm, points, status "
    "FROM fabric_rolls WHERE status = 'available' "
    "ORDER BY length_m COLLATE DEC DESC, code LIMIT 50",
    "dearest-trim-stock | Trim stock by unit cost | SELECT "
    "code, item_code, unit, quantity, unit_cost_cents, "
    "quantity * unit_cost_cents AS stock_value_cents "
    "FROM trim_stock WHERE status != 'exhausted' "
    "ORDER BY unit_cost_cents DESC, code LIMIT 50",
    "soonest-expiring-certificates | Certificates expiring soonest | SELECT "
    "code, kind, issuer, issued_date, expiry_date, "
    "CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER) AS days_left "
    "FROM certificates ORDER BY expiry_date, code LIMIT 50",
    "longest-downtime-jobs | Maintenance jobs with longest downtime | SELECT "
    "mj.code AS job, m.code AS machine, m.kind, mj.scheduled_date, "
    "mj.downtime_minutes, mj.cost_cents, mj.status "
    "FROM maintenance_jobs mj JOIN machines m ON m.id = mj.machine_id "
    "ORDER BY mj.downtime_minutes DESC, job LIMIT 50",
    "largest-meter-readings | Largest meter readings by cost | SELECT "
    "um.code AS meter, um.kind, mr.reading_date, mr.consumption, mr.cost_cents "
    "FROM meter_readings mr JOIN utility_meters um ON um.id = mr.meter_id "
    "ORDER BY mr.cost_cents DESC, meter LIMIT 50",
    "latest-shipments | Most recent shipments by ship date | SELECT "
    "sh.code AS shipment, po.code AS order_code, sh.ship_date, sh.quantity, "
    "sh.method, sh.status FROM shipments sh "
    "JOIN purchase_orders po ON po.id = sh.po_id "
    "ORDER BY sh.ship_date DESC, shipment LIMIT 50",
)
