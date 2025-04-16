"""Round-7 insight reports, seventh family: extremes and tails.

Declared SQL rows over the shared runner: largest orders,
worst defect inspections, slowest samples, heaviest cartons,
largest invoices, highest-value styles, longest rolls, dearest
trims, oldest certificates, longest downtime jobs, largest
meter readings and latest shipments -- tail groupings the
earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_SEVENTH_REPORTS: tuple[Report, ...] = reports(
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
