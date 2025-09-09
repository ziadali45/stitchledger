"""Operations-deep reports: cross-entity operational aggregates.

Declared SQL rows over the shared runner. Each report aggregates in
SQL with the named ``:as_of`` parameter where a date matters; exact
decimal columns go through the ``dec_sum`` aggregate and ``DEC``
collation so money and metres never pass through float.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

OPERATIONS_DEEP_REPORTS: tuple[Report, ...] = reports(
    "ops-buyer-open-value | Open order value by buyer | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, "
    "SUM(po.quantity * po.unit_price_cents) AS open_value_cents "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "GROUP BY b.code ORDER BY open_value_cents DESC, buyer",
    "ops-style-open-quantity | Open quantity by style category | SELECT "
    "s.category, COUNT(DISTINCT s.id) AS styles, SUM(po.quantity) AS open_quantity "
    "FROM purchase_orders po JOIN styles s ON s.id = po.style_id "
    "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
    "GROUP BY s.category ORDER BY open_quantity DESC, s.category",
    "ops-line-operators-gap | Planned versus rostered operators by line | SELECT "
    "sl.code AS line, sl.operators AS planned, "
    "COUNT(lo.id) AS rostered, sl.operators - COUNT(lo.id) AS gap "
    "FROM sewing_lines sl LEFT JOIN line_operators lo "
    "ON lo.line_id = sl.id AND lo.status = 'active' "
    "GROUP BY sl.code, sl.operators ORDER BY gap DESC, line",
    "ops-machine-kind-age | Machines by kind with oldest install | SELECT "
    "kind, COUNT(*) AS machines, MIN(installed_date) AS oldest_installed, "
    "SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active "
    "FROM machines GROUP BY kind ORDER BY machines DESC, kind",
    "ops-maintenance-cost-kind | Maintenance cost and downtime by job kind | SELECT "
    "kind, COUNT(*) AS jobs, SUM(downtime_minutes) AS downtime_minutes, "
    "SUM(cost_cents) AS cost_cents FROM maintenance_jobs "
    "GROUP BY kind ORDER BY cost_cents DESC, kind",
    "ops-meter-kind-cost | Utility cost by meter kind | SELECT "
    "um.kind, COUNT(DISTINCT um.id) AS meters, COUNT(mr.id) AS readings, "
    "COALESCE(SUM(mr.cost_cents), 0) AS cost_cents "
    "FROM utility_meters um LEFT JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind",
    "ops-roll-status-length | Fabric roll length by status | SELECT "
    "status, COUNT(*) AS rolls, dec_sum(length_m) AS length_m, "
    "dec_sum(inspected_m) AS inspected_m FROM fabric_rolls "
    "GROUP BY status ORDER BY rolls DESC, status",
    "ops-roll-colour-length | Fabric roll length by colour | SELECT "
    "colour, COUNT(*) AS rolls, dec_sum(length_m) AS length_m, "
    "MIN(gsm) AS min_gsm, MAX(gsm) AS max_gsm FROM fabric_rolls "
    "GROUP BY colour ORDER BY rolls DESC, colour",
    "ops-reservation-status-metres | Reserved metres by reservation status | SELECT "
    "status, COUNT(*) AS reservations, dec_sum(metres) AS metres "
    "FROM reservations GROUP BY status ORDER BY reservations DESC, status",
    "ops-bundle-stage-quantity | Bundle quantity by stage | SELECT "
    "stage, COUNT(*) AS bundles, SUM(quantity) AS quantity "
    "FROM bundles GROUP BY stage ORDER BY quantity DESC, stage",
    "ops-cutplan-efficiency-band | Cut plans by efficiency band | SELECT "
    "CASE WHEN efficiency_bp >= 8500 THEN 'high' "
    "WHEN efficiency_bp >= 7500 THEN 'medium' ELSE 'low' END AS band, "
    "COUNT(*) AS plans, SUM(planned_qty) AS planned_qty "
    "FROM cut_plans GROUP BY band ORDER BY plans DESC, band",
    "ops-finishing-process-defects | Finishing defects by process | SELECT "
    "process, COUNT(*) AS entries, SUM(quantity) AS quantity, "
    "SUM(defects) AS defects FROM finishing_entries "
    "GROUP BY process ORDER BY defects DESC, process",
    "ops-carton-status-weight | Cartons and gross weight by status | SELECT "
    "status, COUNT(*) AS cartons, SUM(quantity) AS quantity, "
    "dec_sum(gross_weight_kg) AS gross_weight_kg FROM cartons "
    "GROUP BY status ORDER BY cartons DESC, status",
    "ops-shipment-method-quantity | Shipped quantity by method | SELECT "
    "method, COUNT(*) AS shipments, SUM(quantity) AS quantity "
    "FROM shipments GROUP BY method ORDER BY quantity DESC, method",
    "ops-booking-carrier-open | Open bookings by carrier | SELECT "
    "carrier, COUNT(*) AS bookings, MIN(etd) AS next_etd, MIN(cutoff_date) AS next_cutoff "
    "FROM shipment_bookings WHERE status = 'booked' "
    "GROUP BY carrier ORDER BY bookings DESC, carrier",
    "ops-invoice-status-balance | Invoice balance by status | SELECT "
    "status, COUNT(*) AS invoices, SUM(amount_cents) AS amount_cents, "
    "SUM(amount_cents - paid_cents) AS balance_cents FROM invoices "
    "GROUP BY status ORDER BY balance_cents DESC, status",
    "ops-debit-status-balance | Debit note balance by status | SELECT "
    "status, COUNT(*) AS notes, SUM(amount_cents) AS amount_cents, "
    "SUM(amount_cents - paid_cents) AS balance_cents FROM debit_notes "
    "GROUP BY status ORDER BY balance_cents DESC, status",
    "ops-penalty-status-amount | Penalty accruals by status | SELECT "
    "status, COUNT(*) AS accruals, SUM(days_late) AS days_late, "
    "SUM(amount_cents) AS amount_cents FROM penalty_accruals "
    "GROUP BY status ORDER BY amount_cents DESC, status",
    "ops-subcontract-vendor-open | Open subcontract quantity by vendor | SELECT "
    "vendor, COUNT(*) AS orders, SUM(quantity) AS quantity, "
    "SUM(received_qty) AS received_qty, SUM(rejected_qty) AS rejected_qty "
    "FROM subcontract_orders WHERE status NOT IN ('closed', 'cancelled') "
    "GROUP BY vendor ORDER BY quantity DESC, vendor",
    "ops-sample-kind-decision | Samples by kind and status | SELECT "
    "kind, status, COUNT(*) AS samples, MIN(due_date) AS earliest_due "
    "FROM samples GROUP BY kind, status ORDER BY samples DESC, kind, status",
    "ops-inspection-kind-result | Inspections by kind and result | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(defects_found) AS defects_found "
    "FROM inspections GROUP BY kind, result ORDER BY inspections DESC, kind, result",
    "ops-audit-category-severity | Audit findings by category and severity | SELECT "
    "category, severity, COUNT(*) AS findings, MIN(due_date) AS earliest_due "
    "FROM audit_findings WHERE status = 'open' "
    "GROUP BY category, severity ORDER BY findings DESC, category, severity",
    "ops-certificate-kind-expiry | Certificates by kind with next expiry | SELECT "
    "kind, COUNT(*) AS certificates, MIN(expiry_date) AS next_expiry "
    "FROM certificates WHERE status = 'valid' "
    "GROUP BY kind ORDER BY next_expiry, kind",
    "ops-trim-status-value | Trim stock value by status | SELECT "
    "status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS value_cents FROM trim_stock "
    "GROUP BY status ORDER BY value_cents DESC, status",
    "ops-tna-owner-open | Open TNA tasks by owner | SELECT "
    "owner, COUNT(*) AS tasks, MIN(planned_date) AS earliest_planned "
    "FROM tna_tasks WHERE status = 'pending' "
    "GROUP BY owner ORDER BY tasks DESC, owner",
)
