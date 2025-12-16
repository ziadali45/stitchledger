"""Finance-deep reports: order value, cost and collection position.

Declared SQL rows over the shared runner. Orders, invoices, debit
notes, penalties and cost actuals carry the money record; these
reports state exposure and collection from those records by buyer,
order and category.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

FINANCE_DEEP_REPORTS: tuple[Report, ...] = reports(
    "order-value-by-status-month | Order value by status and order month | SELECT "
    "strftime('%Y-%m', order_date) AS month, status, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents "
    "FROM purchase_orders GROUP BY month, status ORDER BY month DESC, value_cents DESC",
    "buyer-price-band | Unit price spread by buyer | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, MIN(po.unit_price_cents) AS cheapest_cents, "
    "MAX(po.unit_price_cents) AS dearest_cents, "
    "SUM(po.quantity * po.unit_price_cents) / SUM(po.quantity) AS avg_price_cents "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "GROUP BY b.code ORDER BY avg_price_cents DESC, buyer",
    "cost-actual-by-category | Recorded cost actuals by category | SELECT "
    "category, COUNT(*) AS entries, SUM(amount_cents) AS amount_cents, "
    "MIN(recorded_date) AS first_recorded, MAX(recorded_date) AS last_recorded "
    "FROM cost_actuals GROUP BY category ORDER BY amount_cents DESC, category",
    "cost-actual-by-order | Cost actuals against order value | SELECT "
    "po.code AS po, po.quantity * po.unit_price_cents AS value_cents, "
    "COALESCE(SUM(ca.amount_cents), 0) AS cost_cents "
    "FROM purchase_orders po LEFT JOIN cost_actuals ca ON ca.po_id = po.id "
    "GROUP BY po.code, value_cents ORDER BY cost_cents DESC, po",
    "debit-note-position | Debit notes issued, paid and outstanding by status | SELECT "
    "status, COUNT(*) AS notes, SUM(amount_cents) AS amount_cents, "
    "SUM(paid_cents) AS paid_cents, SUM(amount_cents - paid_cents) AS outstanding_cents "
    "FROM debit_notes GROUP BY status ORDER BY outstanding_cents DESC, status",
    "penalty-waiver-position | Penalty accruals by status and waiver | SELECT "
    "status, COUNT(*) AS accruals, SUM(amount_cents) AS amount_cents, "
    "SUM(CASE WHEN waiver_reason != '' THEN 1 ELSE 0 END) AS waived "
    "FROM penalty_accruals GROUP BY status ORDER BY amount_cents DESC, status",
    "buyer-overdue-invoices | Overdue invoice count and value by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS overdue_invoices, "
    "SUM(i.amount_cents - i.paid_cents) AS outstanding_cents, "
    "MAX(CAST(julianday(:as_of) - julianday(i.due_date) AS INTEGER)) AS worst_days_overdue "
    "FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
    "WHERE i.status NOT IN ('paid', 'void') AND i.due_date < :as_of "
    "GROUP BY b.code ORDER BY outstanding_cents DESC, buyer",
    "lc-milestone-value-by-order | Letter-of-credit milestone value by order | SELECT "
    "po.code AS po, COUNT(lc.id) AS milestones, SUM(lc.pct_bp) AS total_pct_bp, "
    "SUM(lc.amount_cents) AS amount_cents FROM lc_milestones lc "
    "JOIN purchase_orders po ON po.id = lc.po_id "
    "GROUP BY po.code ORDER BY amount_cents DESC, po",
    "freight-cost-exposure | Active freight quotes by method with rate spread | SELECT "
    "method, COUNT(*) AS quotes, MIN(rate_cents_per_cbm) AS cheapest_cents, "
    "MAX(rate_cents_per_cbm) AS dearest_cents, dec_avg(transit_days) AS avg_transit_days "
    "FROM freight_quotes WHERE status = 'active' "
    "GROUP BY method ORDER BY dearest_cents DESC, method",
    "subcontract-spend-by-vendor | Subcontract spend by vendor and process | SELECT "
    "vendor, process, SUM(quantity) AS quantity, "
    "SUM(quantity * rate_cents_per_piece) AS spend_cents "
    "FROM subcontract_orders GROUP BY vendor, process ORDER BY spend_cents DESC, vendor",
    "incentive-cost-by-scheme | Incentive payout cost by scheme | SELECT "
    "s.code AS scheme, COUNT(p.id) AS payouts, SUM(p.pieces) AS pieces, "
    "SUM(p.amount_cents) AS amount_cents FROM incentive_payouts p "
    "JOIN incentive_schemes s ON s.id = p.scheme_id "
    "GROUP BY s.code ORDER BY amount_cents DESC, scheme",
    "maintenance-kind-cost | Maintenance job cost and downtime by kind | SELECT "
    "kind, status, COUNT(*) AS jobs, SUM(downtime_minutes) AS downtime_minutes, "
    "SUM(cost_cents) AS cost_cents FROM maintenance_jobs "
    "GROUP BY kind, status ORDER BY cost_cents DESC, kind",
    "energy-cost-by-month | Utility cost by month and kind | SELECT "
    "strftime('%Y-%m', mr.reading_date) AS month, um.kind, COUNT(mr.id) AS readings, "
    "SUM(mr.cost_cents) AS cost_cents FROM meter_readings mr "
    "JOIN utility_meters um ON um.id = mr.meter_id "
    "GROUP BY month, um.kind ORDER BY month DESC, cost_cents DESC",
    "trim-inventory-value-by-unit | Trim stock value by unit of measure | SELECT "
    "unit, COUNT(*) AS items, SUM(quantity) AS quantity, "
    "SUM(quantity * unit_cost_cents) AS value_cents FROM trim_stock "
    "GROUP BY unit ORDER BY value_cents DESC, unit",
    "fabric-stock-value-by-colour | Fabric roll length by colour and status | SELECT "
    "colour, status, COUNT(*) AS rolls, dec_sum(length_m) AS length_m "
    "FROM fabric_rolls GROUP BY colour, status ORDER BY rolls DESC, colour",
    "reservation-metres-by-order | Reserved fabric metres by order | SELECT "
    "po.code AS po, COUNT(r.id) AS reservations, dec_sum(r.metres) AS metres "
    "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
    "WHERE r.status = 'held' GROUP BY po.code ORDER BY reservations DESC, po",
    "shipment-value-by-method | Shipped pieces by method and status | SELECT "
    "method, status, COUNT(*) AS shipments, SUM(quantity) AS pieces "
    "FROM shipments GROUP BY method, status ORDER BY pieces DESC, method",
    "container-booking-mix | Shipment bookings by container type and method | SELECT "
    "container_type, method, status, COUNT(*) AS bookings FROM shipment_bookings "
    "GROUP BY container_type, method, status ORDER BY bookings DESC, container_type",
    "amendment-value-impact | Amendment quantity and price changes by kind | SELECT "
    "kind, status, COUNT(*) AS amendments, "
    "SUM(COALESCE(new_quantity, 0)) AS new_quantity_total "
    "FROM order_amendments GROUP BY kind, status ORDER BY amendments DESC, kind",
    "sample-cost-rounds | Sample rounds by kind with decision counts | SELECT "
    "kind, COUNT(*) AS samples, MAX(round_no) AS max_round, "
    "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided "
    "FROM samples GROUP BY kind ORDER BY samples DESC, kind",
    "style-bom-unit-cost | Bill of materials unit cost by style | SELECT "
    "st.code AS style, COUNT(bl.id) AS lines, SUM(bl.unit_cost_cents) AS unit_cost_cents "
    "FROM bom_lines bl JOIN styles st ON st.id = bl.style_id "
    "GROUP BY st.code ORDER BY unit_cost_cents DESC, style",
    "operation-smv-by-style | Operation SMV total by style | SELECT "
    "st.code AS style, COUNT(op.id) AS operations, dec_sum(op.smv_minutes) AS smv_minutes "
    "FROM operations op JOIN styles st ON st.id = op.style_id "
    "GROUP BY st.code ORDER BY operations DESC, style",
    "carton-weight-by-order | Carton gross weight by order | SELECT "
    "po.code AS po, COUNT(c.id) AS cartons, SUM(c.quantity) AS pieces, "
    "dec_sum(c.gross_weight_kg) AS gross_weight_kg FROM cartons c "
    "JOIN purchase_orders po ON po.id = c.po_id "
    "GROUP BY po.code ORDER BY cartons DESC, po",
    "production-output-value | Produced pieces valued at order price by line | SELECT "
    "sl.code AS line, SUM(pe.produced) AS produced, "
    "SUM(pe.produced * po.unit_price_cents) AS value_cents "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "JOIN purchase_orders po ON po.id = pe.po_id "
    "GROUP BY sl.code ORDER BY value_cents DESC, line",
    "buyer-payment-terms | Buyer payment terms against outstanding invoices | SELECT "
    "b.code AS buyer, b.payment_terms_days, COUNT(i.id) AS open_invoices, "
    "COALESCE(SUM(i.amount_cents - i.paid_cents), 0) AS outstanding_cents "
    "FROM buyers b LEFT JOIN invoices i ON i.buyer_id = b.id "
    "AND i.status NOT IN ('paid', 'void') "
    "GROUP BY b.code, b.payment_terms_days ORDER BY outstanding_cents DESC, buyer",
)
