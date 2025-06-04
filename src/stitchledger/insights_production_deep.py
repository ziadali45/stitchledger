"""Production-deep reports: line output, flow and shipment performance.

Declared SQL rows over the shared runner. Production entries,
bundles, cut plans and shipments already record the flow; these
reports aggregate it by line, week, operation and buyer so output
and delay are stated from records, not recollection.
"""

from __future__ import annotations

from stitchledger.report_types import Report, reports

PRODUCTION_DEEP_REPORTS: tuple[Report, ...] = reports(
    "line-output-by-week | Produced and defect pieces by line and ISO week | SELECT "
    "sl.code AS line, strftime('%Y-%W', pe.entry_date) AS week, "
    "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
    "SUM(pe.operators_present) AS operator_hours "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code, week ORDER BY week DESC, produced DESC",
    "line-defect-rate | Defect rate per hundred produced by sewing line | SELECT "
    "sl.code AS line, SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
    "CASE WHEN SUM(pe.produced) > 0 THEN SUM(pe.defects) * 10000 / SUM(pe.produced) "
    "ELSE 0 END AS defect_rate_bp "
    "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
    "GROUP BY sl.code ORDER BY defect_rate_bp DESC, line",
    "bundle-stage-ageing | Open bundles by stage with oldest age in days | SELECT "
    "stage, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "MAX(CAST(julianday(:as_of) - julianday(date(created_at)) AS INTEGER)) AS oldest_days "
    "FROM bundles WHERE status = 'open' GROUP BY stage ORDER BY oldest_days DESC, stage",
    "cutplan-marker-efficiency | Marker efficiency and planned quantity by order | SELECT "
    "po.code AS po, COUNT(cp.id) AS cut_plans, SUM(cp.planned_qty) AS planned_qty, "
    "MIN(cp.efficiency_bp) AS worst_efficiency_bp, MAX(cp.efficiency_bp) AS best_efficiency_bp "
    "FROM cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id "
    "GROUP BY po.code ORDER BY worst_efficiency_bp, po",
    "finishing-throughput-by-process | Finishing quantity and defects by process | SELECT "
    "process, COUNT(*) AS entries, SUM(quantity) AS quantity, SUM(defects) AS defects, "
    "CASE WHEN SUM(quantity) > 0 THEN SUM(defects) * 10000 / SUM(quantity) ELSE 0 END "
    "AS defect_rate_bp FROM finishing_entries "
    "GROUP BY process ORDER BY quantity DESC, process",
    "carton-fill-by-order | Packed cartons and pieces by order and status | SELECT "
    "po.code AS po, c.status, COUNT(*) AS cartons, SUM(c.quantity) AS pieces "
    "FROM cartons c JOIN purchase_orders po ON po.id = c.po_id "
    "GROUP BY po.code, c.status ORDER BY po, c.status",
    "shipment-on-time-by-buyer | Shipments shipped by promised date, by buyer | SELECT "
    "b.code AS buyer, COUNT(s.id) AS shipments, "
    "SUM(CASE WHEN s.ship_date <= po.ship_date THEN 1 ELSE 0 END) AS on_time, "
    "SUM(s.quantity) AS pieces FROM shipments s "
    "JOIN purchase_orders po ON po.id = s.po_id JOIN buyers b ON b.id = po.buyer_id "
    "WHERE s.status IN ('shipped', 'delivered') "
    "GROUP BY b.code ORDER BY on_time, buyer",
    "order-lead-time-by-buyer | Average order-to-ship lead days by buyer | SELECT "
    "b.code AS buyer, COUNT(po.id) AS orders, "
    "CAST(AVG(julianday(po.ship_date) - julianday(po.order_date)) AS INTEGER) AS avg_lead_days, "
    "MIN(CAST(julianday(po.ship_date) - julianday(po.order_date) AS INTEGER)) AS shortest_days "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "GROUP BY b.code ORDER BY avg_lead_days DESC, buyer",
    "buyer-order-mix | Order count, pieces and value by buyer and status | SELECT "
    "b.code AS buyer, po.status, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
    "GROUP BY b.code, po.status ORDER BY value_cents DESC, buyer",
    "style-order-value-rank | Styles ranked by open order value | SELECT "
    "st.code AS style, st.category, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
    "SUM(po.quantity * po.unit_price_cents) AS value_cents "
    "FROM styles st JOIN purchase_orders po ON po.style_id = st.id "
    "WHERE po.status IN ('confirmed', 'in_production') "
    "GROUP BY st.code, st.category ORDER BY value_cents DESC, style",
    "invoice-collection-by-buyer | Invoiced, paid and outstanding by buyer | SELECT "
    "b.code AS buyer, COUNT(i.id) AS invoices, SUM(i.amount_cents) AS invoiced_cents, "
    "SUM(i.paid_cents) AS paid_cents, SUM(i.amount_cents - i.paid_cents) AS outstanding_cents "
    "FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
    "GROUP BY b.code ORDER BY outstanding_cents DESC, buyer",
    "penalty-exposure-by-order | Accrued late-delivery penalty by order | SELECT "
    "po.code AS po, COUNT(pa.id) AS weeks, MAX(pa.days_late) AS worst_days_late, "
    "SUM(pa.amount_cents) AS accrued_cents FROM penalty_accruals pa "
    "JOIN purchase_orders po ON po.id = pa.po_id WHERE pa.status = 'accrued' "
    "GROUP BY po.code ORDER BY accrued_cents DESC, po",
    "lc-milestone-position | Letter-of-credit milestones by status and value | SELECT "
    "status, COUNT(*) AS milestones, SUM(amount_cents) AS amount_cents, "
    "MIN(due_date) AS soonest_due FROM lc_milestones "
    "GROUP BY status ORDER BY soonest_due, status",
    "booking-cutoff-pressure | Bookings by carrier with soonest cutoff | SELECT "
    "carrier, method, COUNT(*) AS bookings, MIN(cutoff_date) AS soonest_cutoff, "
    "MIN(etd) AS soonest_etd FROM shipment_bookings "
    "WHERE status IN ('booked', 'confirmed') "
    "GROUP BY carrier, method ORDER BY soonest_cutoff, carrier",
    "freight-quote-spread | Freight quote rate spread by lane and method | SELECT "
    "origin, destination, method, COUNT(*) AS quotes, "
    "MIN(rate_cents_per_cbm) AS cheapest_cents, MAX(rate_cents_per_cbm) AS dearest_cents "
    "FROM freight_quotes WHERE status = 'active' "
    "GROUP BY origin, destination, method ORDER BY dearest_cents DESC, origin",
    "wash-outcome-by-recipe | Wash batches and shrinkage outcome by recipe | SELECT "
    "wr.code AS recipe, wr.process, COUNT(wb.id) AS batches, SUM(wb.quantity) AS garments, "
    "AVG(wb.shrinkage_bp) AS avg_shrinkage_bp FROM wash_batches wb "
    "JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "GROUP BY wr.code, wr.process ORDER BY batches DESC, recipe",
    "label-issue-by-kind | Label batches issued and voided by kind | SELECT "
    "kind, status, COUNT(*) AS batches, SUM(label_count) AS labels "
    "FROM label_batches GROUP BY kind, status ORDER BY kind, status",
    "maintenance-downtime-by-machine | Downtime minutes and job cost by machine | SELECT "
    "m.code AS machine, m.kind, COUNT(mj.id) AS jobs, "
    "SUM(mj.downtime_minutes) AS downtime_minutes, SUM(mj.cost_cents) AS cost_cents "
    "FROM machines m JOIN maintenance_jobs mj ON mj.machine_id = m.id "
    "GROUP BY m.code, m.kind ORDER BY downtime_minutes DESC, machine",
    "energy-cost-by-meter | Meter consumption cost by utility kind | SELECT "
    "um.kind, um.unit, COUNT(mr.id) AS readings, SUM(mr.cost_cents) AS cost_cents, "
    "MAX(mr.reading_date) AS last_reading FROM utility_meters um "
    "JOIN meter_readings mr ON mr.meter_id = um.id "
    "GROUP BY um.kind, um.unit ORDER BY cost_cents DESC, um.kind",
    "inspection-result-mix | Inspection outcomes by kind and result | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(lot_size) AS lot_pieces, "
    "SUM(defects_found) AS defects_found FROM inspections "
    "GROUP BY kind, result ORDER BY kind, result",
    "defect-category-pareto | Defect counts by category and severity | SELECT "
    "category, severity, SUM(count) AS defects, COUNT(DISTINCT inspection_id) AS inspections "
    "FROM defect_records GROUP BY category, severity ORDER BY defects DESC, category",
    "rework-open-by-defect | Open rework quantity by defect code | SELECT "
    "defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces, "
    "MIN(opened_date) AS oldest_opened FROM rework_orders WHERE status = 'open' "
    "GROUP BY defect_code ORDER BY pieces DESC, defect_code",
    "sample-round-outcomes | Samples by kind, round and status | SELECT "
    "kind, round_no, status, COUNT(*) AS samples, MIN(due_date) AS soonest_due "
    "FROM samples GROUP BY kind, round_no, status ORDER BY kind, round_no, status",
    "subcontract-vendor-position | Subcontract quantity and rejection by vendor | SELECT "
    "vendor, process, COUNT(*) AS orders, SUM(quantity) AS quantity, "
    "SUM(received_qty) AS received, SUM(rejected_qty) AS rejected "
    "FROM subcontract_orders GROUP BY vendor, process ORDER BY quantity DESC, vendor",
    "incentive-payout-by-line | Incentive payouts and pieces by line and period | SELECT "
    "sl.code AS line, ip.period, COUNT(ip.id) AS payouts, SUM(ip.pieces) AS pieces, "
    "SUM(ip.amount_cents) AS amount_cents FROM incentive_payouts ip "
    "JOIN sewing_lines sl ON sl.id = ip.line_id "
    "GROUP BY sl.code, ip.period ORDER BY ip.period DESC, amount_cents DESC",
)
