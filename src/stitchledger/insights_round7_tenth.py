"""Round-7 insight reports, tenth family: calendar buckets.

Declared SQL rows over the shared runner: orders by ship week,
production by weekday, inspections by weekday, cartons by
creation month, invoices by due month, styles by season month,
rolls by receipt week, trims by creation month, samples by due
month, certificates by expiry year, maintenance by scheduled
week and meter readings by weekday -- calendar groupings the
earlier families do not use.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

ROUND7_TENTH_REPORTS: tuple[Report, ...] = reports(
    "orders-by-ship-week | Orders and pieces by ship week | SELECT "
    "strftime('%Y-W%W', ship_date) AS ship_week, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents "
    "FROM purchase_orders WHERE status NOT IN ('closed', 'cancelled') "
    "GROUP BY ship_week ORDER BY ship_week",
    "production-by-weekday | Production and defects by weekday | SELECT "
    "strftime('%w', entry_date) AS weekday, COUNT(DISTINCT entry_date) AS days, "
    "SUM(produced) AS produced, SUM(defects) AS defects "
    "FROM production_entries GROUP BY weekday ORDER BY weekday",
    "inspections-by-weekday | Inspections and defects by weekday | SELECT "
    "strftime('%w', inspected_date) AS weekday, COUNT(*) AS inspections, "
    "SUM(defects_found) AS defects, "
    "SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted "
    "FROM inspections WHERE inspected_date != '' "
    "GROUP BY weekday ORDER BY weekday",
    "cartons-by-creation-month | Cartons packed by creation month | SELECT "
    "substr(created_at, 1, 7) AS created_month, COUNT(*) AS cartons, "
    "SUM(quantity) AS pieces, dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
    "FROM cartons GROUP BY created_month ORDER BY created_month DESC",
    "invoices-by-due-month | Invoices outstanding by due month | SELECT "
    "substr(due_date, 1, 7) AS due_month, COUNT(*) AS invoices, "
    "SUM(amount_cents) AS billed_cents, SUM(paid_cents) AS paid_cents, "
    "SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM invoices WHERE status != 'void' "
    "GROUP BY due_month ORDER BY due_month",
    "orders-by-season-month | Orders by ship month across seasons | SELECT "
    "substr(ship_date, 6, 2) AS ship_month, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces FROM purchase_orders "
    "GROUP BY ship_month ORDER BY ship_month",
    "rolls-by-receipt-week | Fabric rolls received by week | SELECT "
    "strftime('%Y-W%W', received_date) AS received_week, COUNT(*) AS rolls, "
    "dec_round(dec_sum(length_m), 1) AS length_m "
    "FROM fabric_rolls WHERE received_date != '' "
    "GROUP BY received_week ORDER BY received_week DESC",
    "trims-by-creation-month | Trim stock created by month | SELECT "
    "substr(created_at, 1, 7) AS created_month, COUNT(*) AS items, "
    "SUM(quantity * unit_cost_cents) AS stock_value_cents "
    "FROM trim_stock GROUP BY created_month ORDER BY created_month DESC",
    "samples-by-due-month | Samples due by month and status | SELECT "
    "substr(due_date, 1, 7) AS due_month, status, COUNT(*) AS samples "
    "FROM samples GROUP BY due_month, status ORDER BY due_month, status",
    "certificates-by-expiry-year | Certificates by expiry year | SELECT "
    "substr(expiry_date, 1, 4) AS expiry_year, COUNT(*) AS certificates, "
    "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
    "FROM certificates GROUP BY expiry_year ORDER BY expiry_year",
    "maintenance-by-scheduled-week | Maintenance jobs by scheduled week | SELECT "
    "strftime('%Y-W%W', scheduled_date) AS scheduled_week, COUNT(*) AS jobs, "
    "SUM(downtime_minutes) AS downtime_minutes, SUM(cost_cents) AS cost_cents "
    "FROM maintenance_jobs GROUP BY scheduled_week ORDER BY scheduled_week DESC",
    "meter-readings-by-weekday | Meter readings and cost by weekday | SELECT "
    "strftime('%w', reading_date) AS weekday, COUNT(*) AS readings, "
    "dec_round(dec_sum(consumption), 2) AS consumption, SUM(cost_cents) AS cost_cents "
    "FROM meter_readings GROUP BY weekday ORDER BY weekday",
)
