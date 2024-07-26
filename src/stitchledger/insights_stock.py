"""Stock, production, inspection and shipment reports.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
adding a report is adding a row here, not copying a handler.
"""

from __future__ import annotations

from stitchledger.report_types import R, Report

STOCK_REPORTS: tuple[Report, ...] = (
    R(
        "trim-stock-value",
        "Trim quantity and stock value by item",
        "SELECT item_code, unit, COUNT(*) AS stock_rows, SUM(quantity) AS quantity,"
        " SUM(quantity * unit_cost_cents) AS value_cents,"
        " SUM(CASE WHEN status = 'low' THEN 1 ELSE 0 END) AS low_rows"
        " FROM trim_stock GROUP BY item_code, unit"
        " ORDER BY value_cents DESC LIMIT :limit",
    ),
    R(
        "bundles-by-colour-size",
        "Cut bundles and pieces by colour, size and stage",
        "SELECT colour, size, stage, COUNT(*) AS bundles, SUM(quantity) AS pieces"
        " FROM bundles GROUP BY colour, size, stage"
        " ORDER BY colour, size, stage LIMIT :limit",
    ),
    R(
        "production-by-order",
        "Produced, defects and defect rate by purchase order",
        "SELECT po.code AS po, COUNT(pe.id) AS entries,"
        " COALESCE(SUM(pe.produced), 0) AS produced,"
        " COALESCE(SUM(pe.defects), 0) AS defects,"
        " CASE WHEN COALESCE(SUM(pe.produced), 0) > 0"
        " THEN ROUND(100.0 * SUM(pe.defects) / SUM(pe.produced), 2) ELSE 0 END"
        " AS defect_rate_pct"
        " FROM purchase_orders po"
        " LEFT JOIN production_entries pe ON pe.po_id = po.id"
        " GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    R(
        "hourly-output-profile",
        "Produced and defects by hour of shift",
        "SELECT hour, COUNT(*) AS entries, SUM(produced) AS produced,"
        " SUM(defects) AS defects,"
        " ROUND(AVG(operators_present), 2) AS avg_operators_present"
        " FROM production_entries GROUP BY hour ORDER BY hour LIMIT :limit",
    ),
    R(
        "inspections-by-kind",
        "Inspection lots, sample and defects by kind and result",
        "SELECT kind, status, result, COUNT(*) AS lots,"
        " SUM(sample_size) AS sampled, SUM(defects_found) AS defects"
        " FROM inspections GROUP BY kind, status, result"
        " ORDER BY kind, status, result LIMIT :limit",
    ),
    R(
        "rework-by-defect",
        "Rework orders and pieces by defect code and status",
        "SELECT defect_code, status, COUNT(*) AS orders, SUM(quantity) AS pieces"
        " FROM rework_orders GROUP BY defect_code, status"
        " ORDER BY pieces DESC LIMIT :limit",
    ),
    R(
        "cartons-by-order",
        "Cartons, pieces and gross weight by purchase order",
        "SELECT po.code AS po, COUNT(c.id) AS cartons,"
        " COALESCE(SUM(c.quantity), 0) AS pieces,"
        " COALESCE(SUM(CAST(c.gross_weight_kg AS REAL)), 0) AS gross_weight_kg,"
        " SUM(CASE WHEN c.status = 'held' THEN 1 ELSE 0 END) AS held_cartons"
        " FROM purchase_orders po LEFT JOIN cartons c ON c.po_id = po.id"
        " GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    R(
        "invoices-by-buyer-status",
        "Invoiced, paid and outstanding by buyer and status",
        "SELECT b.code AS buyer, i.status, COUNT(*) AS invoices,"
        " SUM(i.amount_cents) AS amount_cents, SUM(i.paid_cents) AS paid_cents,"
        " SUM(i.amount_cents - i.paid_cents) AS outstanding_cents"
        " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
        " GROUP BY b.code, i.status ORDER BY b.code, i.status LIMIT :limit",
    ),
    R(
        "certificates-by-kind",
        "Certificates by kind and status with earliest expiry",
        "SELECT kind, status, COUNT(*) AS certificates,"
        " MIN(expiry_date) AS earliest_expiry,"
        " SUM(CASE WHEN julianday(expiry_date) - julianday(:as_of) <= 90"
        " AND status IN ('valid','expiring') THEN 1 ELSE 0 END) AS expiring_90d"
        " FROM certificates GROUP BY kind, status"
        " ORDER BY kind, status LIMIT :limit",
    ),
    R(
        "tna-by-owner",
        "TNA tasks and overdue count by owner and status",
        "SELECT owner, status, COUNT(*) AS tasks,"
        " SUM(CASE WHEN status IN ('pending','blocked')"
        " AND planned_date < :as_of THEN 1 ELSE 0 END) AS overdue_tasks,"
        " MIN(planned_date) AS earliest_planned"
        " FROM tna_tasks GROUP BY owner, status"
        " ORDER BY owner, status LIMIT :limit",
    ),
    R(
        "supplier-rejection",
        "Rolls passed and rejected by fabric supplier",
        "SELECT supplier, COUNT(*) AS rolls,"
        " SUM(CASE WHEN status IN ('inspected','reserved','issued','exhausted')"
        " THEN 1 ELSE 0 END) AS passed_rolls,"
        " SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_rolls,"
        " COALESCE(SUM(points), 0) AS total_points"
        " FROM fabric_rolls GROUP BY supplier"
        " ORDER BY rejected_rolls DESC, supplier LIMIT :limit",
    ),
    R(
        "inventory-by-status",
        "Fabric rolls and metres by status",
        "SELECT status, COUNT(*) AS rolls,"
        " COALESCE(SUM(CAST(length_m AS REAL)), 0) AS metres"
        " FROM fabric_rolls GROUP BY status ORDER BY status LIMIT :limit",
    ),
    R(
        "remnant-stock-by-colour",
        "Remnants and metres by colour, shade lot and status",
        "SELECT colour, shade_lot, status, COUNT(*) AS remnants,"
        " COALESCE(SUM(CAST(metres AS REAL)), 0) AS metres"
        " FROM remnants GROUP BY colour, shade_lot, status"
        " ORDER BY colour, shade_lot, status LIMIT :limit",
    ),
    R(
        "lc-by-status",
        "Letter-of-credit milestones and amount by status",
        "SELECT status, COUNT(*) AS milestones,"
        " COALESCE(SUM(amount_cents), 0) AS amount_cents,"
        " MIN(due_date) AS earliest_due"
        " FROM lc_milestones GROUP BY status ORDER BY status LIMIT :limit",
    ),
    R(
        "capa-by-status",
        "CAPA actions by status with overdue count",
        "SELECT status, COUNT(*) AS actions,"
        " SUM(CASE WHEN status NOT IN ('done','verified') AND due_date < :as_of"
        " THEN 1 ELSE 0 END) AS overdue_actions,"
        " SUM(CASE WHEN evidence = '' THEN 1 ELSE 0 END) AS without_evidence"
        " FROM capa_actions GROUP BY status ORDER BY status LIMIT :limit",
    ),
    R(
        "finishing-by-process-status",
        "Finishing entries, quantity and defects by process and status",
        "SELECT process, status, COUNT(*) AS entries,"
        " COALESCE(SUM(quantity), 0) AS quantity,"
        " COALESCE(SUM(defects), 0) AS defects"
        " FROM finishing_entries GROUP BY process, status"
        " ORDER BY process, status LIMIT :limit",
    ),
    R(
        "shipment-paper",
        "Shipments with linked carton pieces, invoices and tracking",
        "SELECT s.code AS shipment, po.code AS po, s.quantity,"
        " COALESCE((SELECT SUM(c.quantity) FROM shipment_cartons sc"
        " JOIN cartons c ON c.id = sc.carton_id WHERE sc.shipment_id = s.id), 0)"
        " AS linked_pieces,"
        " (SELECT COUNT(*) FROM invoices i WHERE i.po_id = s.po_id"
        " AND i.status != 'void') AS invoices,"
        " CASE WHEN s.tracking_ref = '' THEN 0 ELSE 1 END AS tracking_present"
        " FROM shipments s JOIN purchase_orders po ON po.id = s.po_id"
        " ORDER BY s.ship_date, s.code LIMIT :limit",
    ),
    R(
        "grade-rules-by-style",
        "Grading rules, measurements and sizes by style",
        "SELECT s.code AS style, COUNT(g.id) AS rules,"
        " COUNT(DISTINCT g.measurement) AS measurements,"
        " COUNT(DISTINCT g.size) AS sizes"
        " FROM styles s LEFT JOIN grade_rules g ON g.style_id = s.id"
        " GROUP BY s.code ORDER BY s.code LIMIT :limit",
    ),
    R(
        "shade-lots",
        "Inspected shade lots with rolls, metres and oldest receipt",
        "SELECT fabric_code, colour, shade_lot, COUNT(*) AS rolls,"
        " COALESCE(SUM(CAST(inspected_m AS REAL)), 0) AS inspected_m,"
        " MIN(received_date) AS oldest_received,"
        " CAST(julianday(:as_of) - julianday(MIN(received_date)) AS INTEGER) AS age_days"
        " FROM fabric_rolls WHERE status IN ('inspected', 'reserved')"
        " GROUP BY fabric_code, colour, shade_lot"
        " ORDER BY fabric_code, colour, shade_lot LIMIT :limit",
    ),
    R(
        "bookings-by-carrier",
        "Active shipment bookings, orders and quantity by carrier and method",
        "SELECT b.carrier, b.method, COUNT(*) AS bookings,"
        " COUNT(DISTINCT b.po_id) AS orders, SUM(po.quantity) AS quantity,"
        " MIN(b.cutoff_date) AS next_cutoff"
        " FROM shipment_bookings b JOIN purchase_orders po ON po.id = b.po_id"
        " WHERE b.status IN ('booked', 'confirmed', 'loaded')"
        " GROUP BY b.carrier, b.method ORDER BY next_cutoff LIMIT :limit",
    ),
    R(
        "cutoffs-next-14-days",
        "Bookings with a cutoff inside the next fourteen days",
        "SELECT b.code AS booking, po.code AS po, b.carrier, b.method,"
        " b.cutoff_date, b.etd, b.status,"
        " CAST(julianday(b.cutoff_date) - julianday(:as_of) AS INTEGER) AS days_to_cutoff"
        " FROM shipment_bookings b JOIN purchase_orders po ON po.id = b.po_id"
        " WHERE b.status IN ('booked', 'confirmed')"
        " AND b.cutoff_date BETWEEN :as_of AND date(:as_of, '+14 days')"
        " ORDER BY b.cutoff_date, b.code LIMIT :limit",
    ),
    R(
        "freight-quotes-by-lane",
        "Valid freight quotes with cheapest rate by lane and method",
        "SELECT origin, destination, method, COUNT(*) AS quotes,"
        " MIN(rate_cents_per_cbm) AS cheapest_rate_cents,"
        " MIN(transit_days) AS fastest_days, MAX(valid_until) AS latest_valid_until"
        " FROM freight_quotes WHERE status = 'active' AND valid_until >= :as_of"
        " GROUP BY origin, destination, method"
        " ORDER BY origin, destination, method LIMIT :limit",
    ),
    R(
        "labels-by-kind",
        "Live label batches and serials by kind and status",
        "SELECT kind, status, COUNT(*) AS batches, SUM(label_count) AS labels,"
        " MIN(start_serial) AS first_serial,"
        " MAX(start_serial + label_count - 1) AS last_serial"
        " FROM label_batches WHERE status != 'void'"
        " GROUP BY kind, status ORDER BY kind, status LIMIT :limit",
    ),
    R(
        "barcode-assignments",
        "Active UPC assignments by style with colour/size coverage",
        "SELECT st.code AS style, COUNT(*) AS assignments,"
        " COUNT(DISTINCT ba.colour) AS colours, COUNT(DISTINCT ba.size) AS sizes"
        " FROM barcode_assignments ba JOIN styles st ON st.id = ba.style_id"
        " WHERE ba.status = 'active' GROUP BY st.code ORDER BY st.code LIMIT :limit",
    ),
    R(
        "label-batches-open",
        "Issued label batches not yet printed, by order",
        "SELECT lb.code AS batch, po.code AS po, lb.kind, lb.prefix,"
        " lb.start_serial, lb.start_serial + lb.label_count - 1 AS end_serial,"
        " lb.label_count AS labels"
        " FROM label_batches lb JOIN purchase_orders po ON po.id = lb.po_id"
        " WHERE lb.status = 'issued' ORDER BY lb.prefix, lb.start_serial LIMIT :limit",
    ),
    R(
        "wash-batches-by-recipe",
        "Wash batches and pieces by recipe and status",
        "SELECT r.code AS recipe, r.process, b.status, COUNT(*) AS batches,"
        " SUM(b.quantity) AS pieces"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
        " GROUP BY r.code, r.process, b.status"
        " ORDER BY r.code, b.status LIMIT :limit",
    ),
    R(
        "wash-pass-rate",
        "Completed wash pass rate and shrinkage by process",
        "SELECT r.process, COUNT(*) AS done_batches,"
        " SUM(CASE WHEN b.result = 'pass' THEN 1 ELSE 0 END) AS passed,"
        " ROUND(AVG(b.shrinkage_bp)) AS avg_shrinkage_bp"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
        " WHERE b.status = 'done' GROUP BY r.process ORDER BY r.process LIMIT :limit",
    ),
    R(
        "recipes-by-process",
        "Active wash recipes by process with temperature and cycle",
        "SELECT process, COUNT(*) AS recipes, MIN(temp_c) AS min_temp_c,"
        " MAX(temp_c) AS max_temp_c, ROUND(AVG(cycle_minutes)) AS avg_cycle_minutes"
        " FROM wash_recipes WHERE status = 'active'"
        " GROUP BY process ORDER BY process LIMIT :limit",
    ),
    R(
        "labels-by-prefix",
        "Live label serials allocated by prefix",
        "SELECT prefix, COUNT(*) AS batches, SUM(label_count) AS labels,"
        " MIN(start_serial) AS first_serial,"
        " MAX(start_serial + label_count - 1) AS last_serial"
        " FROM label_batches WHERE status != 'void'"
        " GROUP BY prefix ORDER BY prefix LIMIT :limit",
    ),
    R(
        "operators-by-grade",
        "Active operators and average efficiency by skill grade",
        "SELECT skill_grade, COUNT(*) AS operators,"
        " ROUND(AVG(efficiency_bp)) AS avg_efficiency_bp,"
        " MIN(efficiency_bp) AS lowest_bp, MAX(efficiency_bp) AS highest_bp"
        " FROM line_operators WHERE status = 'active'"
        " GROUP BY skill_grade ORDER BY skill_grade LIMIT :limit",
    ),
    R(
        "absence-by-line",
        "Average operators present against roster by line",
        "SELECT l.code AS line, l.operators AS roster, COUNT(e.id) AS entry_hours,"
        " ROUND(AVG(e.operators_present), 1) AS avg_present,"
        " SUM(e.produced) AS produced"
        " FROM sewing_lines l LEFT JOIN production_entries e ON e.line_id = l.id"
        " WHERE l.status = 'active' GROUP BY l.code, l.operators"
        " ORDER BY l.code LIMIT :limit",
    ),
    R(
        "barcode-by-style",
        "Active barcode assignments by style",
        "SELECT s.code AS style, COUNT(*) AS assignments,"
        " COUNT(DISTINCT a.colour) AS colours, COUNT(DISTINCT a.size) AS sizes"
        " FROM barcode_assignments a JOIN styles s ON s.id = a.style_id"
        " WHERE a.status = 'active' GROUP BY s.code ORDER BY s.code LIMIT :limit",
    ),
    R(
        "maintenance-by-machine",
        "Completed maintenance downtime and cost by machine",
        "SELECT m.code AS machine, m.kind, COUNT(j.id) AS jobs_done,"
        " SUM(CASE WHEN j.kind = 'breakdown' THEN 1 ELSE 0 END) AS breakdowns,"
        " COALESCE(SUM(j.downtime_minutes), 0) AS downtime_minutes,"
        " COALESCE(SUM(j.cost_cents), 0) AS cost_cents"
        " FROM machines m LEFT JOIN maintenance_jobs j"
        " ON j.machine_id = m.id AND j.status = 'done'"
        " GROUP BY m.code, m.kind ORDER BY downtime_minutes DESC LIMIT :limit",
    ),
    R(
        "open-maintenance-jobs",
        "Open maintenance jobs by scheduled date",
        "SELECT j.code, m.code AS machine, j.kind, j.scheduled_date, j.status,"
        " CAST(julianday(j.scheduled_date) - julianday(:as_of) AS INTEGER)"
        " AS days_until_due FROM maintenance_jobs j"
        " JOIN machines m ON m.id = j.machine_id"
        " WHERE j.status IN ('scheduled','in_progress')"
        " ORDER BY j.scheduled_date LIMIT :limit",
    ),
    R(
        "utility-by-meter",
        "Lifetime consumption and cost by utility meter",
        "SELECT m.code AS meter, m.kind, m.unit, COUNT(r.id) AS readings,"
        " COALESCE(SUM(CAST(r.consumption AS REAL)), 0) AS consumption,"
        " COALESCE(SUM(r.cost_cents), 0) AS cost_cents"
        " FROM utility_meters m LEFT JOIN meter_readings r"
        " ON r.meter_id = m.id AND r.status = 'recorded'"
        " GROUP BY m.code, m.kind, m.unit ORDER BY cost_cents DESC LIMIT :limit",
    ),
    R(
        "meter-readings-recent",
        "Latest recorded reading per meter",
        "SELECT m.code AS meter, m.kind, MAX(r.reading_date) AS last_reading,"
        " CAST(julianday(:as_of) - julianday(MAX(r.reading_date)) AS INTEGER)"
        " AS days_since FROM utility_meters m"
        " LEFT JOIN meter_readings r ON r.meter_id = m.id AND r.status = 'recorded'"
        " WHERE m.status = 'active' GROUP BY m.code, m.kind"
        " ORDER BY days_since DESC LIMIT :limit",
    ),
    R(
        "wash-by-result",
        "Wash batches by result and process",
        "SELECT r.process, b.status, COALESCE(NULLIF(b.result, ''), 'pending')"
        " AS result, COUNT(*) AS batches, SUM(b.quantity) AS pieces"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
        " GROUP BY r.process, b.status, result"
        " ORDER BY r.process, b.status LIMIT :limit",
    ),
    R(
        "labels-by-status",
        "Label batches and serials by status",
        "SELECT status, kind, COUNT(*) AS batches, SUM(label_count) AS labels"
        " FROM label_batches GROUP BY status, kind"
        " ORDER BY status, kind LIMIT :limit",
    ),
    R(
        "samples-by-decision",
        "Samples by stage and decision status",
        "SELECT kind, status, COUNT(*) AS samples,"
        " ROUND(AVG(round_no), 2) AS avg_rounds FROM samples"
        " GROUP BY kind, status ORDER BY kind, status LIMIT :limit",
    ),
    R(
        "certifications-by-level",
        "Active certifications by level and expiry horizon",
        "SELECT level, COUNT(*) AS certifications,"
        " SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired,"
        " SUM(CASE WHEN expiry_date >= :as_of"
        " AND expiry_date <= date(:as_of, '+30 days') THEN 1 ELSE 0 END)"
        " AS expiring_soon FROM operator_certifications"
        " WHERE status = 'active' GROUP BY level ORDER BY level LIMIT :limit",
    ),
    R(
        "quotes-by-method",
        "Active freight quotes and rate range by method",
        "SELECT method, COUNT(*) AS quotes,"
        " MIN(rate_cents_per_cbm) AS cheapest_cents_per_cbm,"
        " MAX(rate_cents_per_cbm) AS dearest_cents_per_cbm,"
        " ROUND(AVG(transit_days), 1) AS avg_transit_days"
        " FROM freight_quotes WHERE status = 'active'"
        " GROUP BY method ORDER BY method LIMIT :limit",
    ),
)
