"""Round-6 insight reports: exposure, yield and coverage questions.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`.
Each report answers one question the earlier families do not: payment
terms exposure, development pipeline, matrix spread, marker yield,
operator productivity, sample coverage, evidence gaps, transit time,
shrinkage against target, and label/barcode coverage. Decimal
aggregates go through the exact dec_* functions; money stays integer
cents; the runner appends the bound limit once.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import CONFIRMED_ORDER_FILTER, Report, reports
from stitchledger.sql_fragments import declared_sql

ROUND6_REPORTS: tuple[Report, ...] = reports(
    declared_sql(
        "buyer-payment-terms-exposure | Open order value by buyer payment terms | SELECT "
        "b.code AS buyer, b.payment_terms_days, COUNT(po.id) AS orders, "
        "SUM(po.quantity * po.unit_price_cents) AS value_cents FROM buyers b "
        "JOIN purchase_orders po ON po.buyer_id = b.id ",
        CONFIRMED_ORDER_FILTER,
        "GROUP BY b.code, b.payment_terms_days ORDER BY value_cents DESC",
    ),
    "style-development-pipeline | Styles by development status and category | SELECT "
    "status, category, COUNT(*) AS styles, dec_round(dec_sum(smv_minutes), 2) AS smv_total "
    "FROM styles GROUP BY status, category ORDER BY status, styles DESC",
    declared_sql(
        "order-lead-time-by-buyer | Average order-to-ship lead days by buyer | SELECT ",
        rt.BUYER_ORDER_COUNT,
        "dec_avg(CAST(julianday(po.ship_date) - julianday(po.order_date) AS INTEGER), 1) "
        "AS lead_days, "
        "MIN(po.ship_date) AS next_ship FROM buyers b "
        "JOIN purchase_orders po ON po.buyer_id = b.id ",
        CONFIRMED_ORDER_FILTER,
        "GROUP BY b.code ORDER BY lead_days DESC",
    ),
    "po-matrix-size-spread | Size count and largest size share per open order | SELECT "
    "po.code AS po, COUNT(DISTINCT pl.size) AS sizes, COUNT(DISTINCT pl.colour) AS colours, "
    "SUM(pl.quantity) AS matrix_pieces, MAX(pl.quantity) AS largest_cell "
    "FROM purchase_orders po JOIN po_lines pl ON pl.po_id = po.id "
    + CONFIRMED_ORDER_FILTER
    + "GROUP BY po.id ORDER BY sizes DESC, po.code",
    "bom-wastage-by-style | BOM wastage allowance weighted by consumption per style | SELECT "
    "s.code AS style, COUNT(b.id) AS bom_lines, "
    "dec_round(dec_div(dec_sum(dec_mul(b.consumption, b.wastage_bp)), "
    "dec_sum(b.consumption)), 0) AS weighted_wastage_bp "
    "FROM styles s JOIN bom_lines b ON b.style_id = s.id "
    "GROUP BY s.code ORDER BY weighted_wastage_bp COLLATE DEC DESC",
    "operation-smv-by-machine | Operation SMV load by machine type and grade | SELECT "
    "machine, grade, COUNT(*) AS operations, "
    "dec_round(dec_sum(smv_minutes), 3) AS smv_minutes, "
    "dec_round(dec_div(dec_sum(smv_minutes), COUNT(*)), 3) AS avg_smv "
    "FROM operations GROUP BY machine, grade ORDER BY smv_minutes COLLATE DEC DESC",
    "fabric-width-gsm-stock | Inspected metres by fabric width and GSM band | SELECT "
    "fabric_code, width_cm, gsm, COUNT(*) AS rolls, "
    "dec_round(dec_sum(inspected_m), 1) AS inspected_m FROM fabric_rolls "
    "WHERE status IN ('inspected','reserved') "
    "GROUP BY fabric_code, width_cm, gsm ORDER BY inspected_m COLLATE DEC DESC",
    "trim-stock-by-unit | Trim stock quantity and value by unit and status | SELECT "
    "unit, status, COUNT(*) AS items, SUM(quantity) AS quantity, "
    + rt.TRIM_VALUE_SUM
    + "GROUP BY unit, status ORDER BY value_cents DESC",
    "reservation-held-by-ship-week | Held reservation metres by order ship week | SELECT "
    "strftime('%Y-W%W', po.ship_date) AS ship_week, COUNT(*) AS reservations, "
    "dec_round(dec_sum(r.metres), 1) AS held_m, COUNT(DISTINCT po.id) AS orders "
    + rt.RESERVATION_ORDER_FROM
    + "WHERE r.status = 'held' GROUP BY ship_week ORDER BY ship_week",
    "cut-plan-marker-yield | Planned pieces per marker metre by cut plan | SELECT "
    "cp.code AS cut_plan, po.code AS po, cp.planned_qty, cp.marker_length_m, cp.plies, "
    "dec_round(dec_div(cp.planned_qty, dec_mul(cp.marker_length_m, cp.plies)), 3) "
    "AS pieces_per_metre, cp.efficiency_bp FROM cut_plans cp "
    "JOIN purchase_orders po ON po.id = cp.po_id WHERE cp.status != 'cancelled' "
    "ORDER BY pieces_per_metre COLLATE DEC DESC",
    "bundle-stage-colour-mix | Open bundle pieces by stage and colour | SELECT "
    "stage, colour, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "COUNT(DISTINCT size) AS sizes FROM bundles WHERE status = 'open' "
    "GROUP BY stage, colour ORDER BY pieces DESC",
    "line-operator-efficiency-bands | Active operators by efficiency band and grade | SELECT "
    "skill_grade, CASE WHEN efficiency_bp >= 9000 THEN '90_plus' "
    "WHEN efficiency_bp >= 7500 THEN '75_90' WHEN efficiency_bp >= 6000 THEN '60_75' "
    "ELSE 'under_60' END AS band, COUNT(*) AS operators FROM line_operators "
    "WHERE status = 'active' GROUP BY skill_grade, band "
    "ORDER BY skill_grade, band",
    declared_sql(
        "production-operator-productivity | Produced pieces per "
        "operator present by line | SELECT "
        "sl.code AS line, SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
        "ROUND(SUM(pe.produced) * 1.0 / NULLIF(SUM(pe.operators_present), 0), 2) "
        "AS pieces_per_operator_hour FROM production_entries pe ",
        rt.SEWING_LINE_JOIN,
        "GROUP BY sl.code ORDER BY pieces_per_operator_hour DESC",
    ),
    "inspection-sample-coverage | Sample share of lot by inspection kind and result | SELECT "
    "kind, result, COUNT(*) AS inspections, SUM(lot_size) AS lot_pieces, "
    "SUM(sample_size) AS sampled, "
    + rt.pct("SUM(sample_size)", "SUM(lot_size)", "sample_pct")
    + ", "
    + rt.DEFECT_SUM_FROM
    + "GROUP BY kind, result ORDER BY kind, result",
    "defect-critical-share-by-category | Critical share of defect counts by category | SELECT "
    "category, SUM(count) AS defects, "
    "SUM(CASE WHEN severity = 'critical' THEN count ELSE 0 END) AS critical, "
    + rt.pct(
        "SUM(CASE WHEN severity = 'critical' THEN count ELSE 0 END)", "SUM(count)", "critical_pct"
    )
    + "FROM defect_records "
    "GROUP BY category ORDER BY critical_pct DESC",
    "rework-open-by-defect-age | Open rework pieces by defect and oldest opening | SELECT "
    "defect_code, COUNT(*) AS orders, SUM(quantity) AS pieces, "
    "MIN(opened_date) AS oldest_opened, "
    "CAST(julianday(:as_of) - julianday(MIN(opened_date)) AS INTEGER) AS oldest_age_days "
    "FROM rework_orders WHERE status IN ('open','in_progress') "
    "GROUP BY defect_code ORDER BY oldest_age_days DESC",
    "carton-weight-by-colour-status | Carton gross weight and pieces by colour and status | SELECT "
    "colour, status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
    "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg, "
    "dec_round(dec_div(dec_sum(gross_weight_kg), SUM(quantity)), 4) AS kg_per_piece "
    "FROM cartons GROUP BY colour, status ORDER BY gross_kg COLLATE DEC DESC",
    "shipment-method-month-quantity | Shipped quantity by method and ship month | SELECT "
    "method, strftime('%Y-%m', ship_date) AS ship_month, COUNT(*) AS shipments, "
    "SUM(quantity) AS pieces FROM shipments WHERE status != 'cancelled' "
    "GROUP BY method, ship_month ORDER BY ship_month, pieces DESC",
    declared_sql(
        "invoice-unpaid-by-due-month | Unpaid invoice balance by due month | SELECT b.currency, "
        "strftime('%Y-%m', i.due_date) AS due_month, COUNT(*) AS invoices, "
        "SUM(i.amount_cents) AS invoiced_cents, SUM(i.paid_cents) AS paid_cents, "
        "SUM(i.amount_cents - i.paid_cents) AS unpaid_cents FROM invoices i JOIN buyers b ON "
        "b.id=i.buyer_id "
        "WHERE i.status IN ('issued','part_paid','overdue') ",
        "GROUP BY b.currency, due_month ORDER BY due_month",
    ),
    "certificate-scope-expiry | Certificates by scope with nearest expiry | SELECT "
    "kind, scope, COUNT(*) AS certificates, MIN(expiry_date) AS nearest_expiry, "
    + rt.CERT_EXPIRED_SUM
    + "FROM certificates GROUP BY kind, scope ORDER BY nearest_expiry",
    "tna-slip-by-owner | Completed TNA task slip days by owner | SELECT "
    "COALESCE(NULLIF(owner, ''), 'unassigned') AS owner, COUNT(*) AS done_tasks, "
    "SUM(CASE WHEN done_date > planned_date THEN 1 ELSE 0 END) AS late, "
    "dec_avg(CAST(julianday(done_date) - julianday(planned_date) AS INTEGER), 1) AS avg_slip_days, "
    "MAX(CAST(julianday(done_date) - julianday(planned_date) AS INTEGER)) AS worst_slip_days "
    "FROM tna_tasks WHERE status = 'done' AND done_date IS NOT NULL "
    "GROUP BY owner ORDER BY avg_slip_days DESC",
    "capa-evidence-gaps | Done or verified CAPA actions without recorded evidence | SELECT "
    "c.code AS capa, c.status, c.owner, c.due_date, f.code AS finding, f.severity "
    "FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id "
    "WHERE c.status IN ('done','verified') AND TRIM(c.evidence) = '' "
    "ORDER BY c.due_date, c.code",
    "grade-tolerance-spread | Grade step against tolerance by style measurement | SELECT "
    "s.code AS style, g.measurement, COUNT(*) AS sizes, "
    "dec_round(dec_max(g.grade_step), 3) AS max_grade_step, "
    "dec_round(dec_min(g.tolerance), 3) AS min_tolerance FROM grade_rules g "
    "JOIN styles s ON s.id = g.style_id "
    "GROUP BY s.code, g.measurement ORDER BY max_grade_step COLLATE DEC DESC",
    "fabric-test-verdict-by-kind | Fabric test pass rate by test kind | SELECT "
    "kind, COUNT(*) AS tests, SUM(CASE WHEN verdict = 'pass' THEN 1 ELSE 0 END) AS passed, "
    "SUM(CASE WHEN verdict = 'fail' THEN 1 ELSE 0 END) AS failed, "
    "SUM(CASE WHEN verdict = 'pending' THEN 1 ELSE 0 END) AS pending "
    "FROM fabric_tests GROUP BY kind ORDER BY failed DESC, kind",
    "remnant-usable-by-shade | Available remnants of ten metres or more by shade lot | SELECT "
    "colour, shade_lot, COUNT(*) AS remnants, "
    "dec_round(dec_sum(metres), 1) AS usable_m, "
    "dec_round(dec_max(metres), 1) AS largest_m FROM remnants "
    "WHERE status = 'available' AND metres COLLATE DEC >= '10' "
    "GROUP BY colour, shade_lot ORDER BY usable_m COLLATE DEC DESC",
    "finishing-defect-rate-by-process | Finishing defects per hundred pieces by process | SELECT "
    "process, COUNT(*) AS entries, SUM(quantity) AS pieces, SUM(defects) AS defects, "
    + rt.pct("SUM(defects)", "SUM(quantity)", "defects_per_100")
    + "FROM finishing_entries GROUP BY process ORDER BY defects_per_100 DESC",
    "shipment-carton-link-coverage | Linked cartons against declared shipment quantity | SELECT "
    "s.code AS shipment, po.code AS po, s.quantity AS declared_pieces, "
    "COUNT(sc.carton_id) AS linked_cartons, "
    "COALESCE(SUM(c.quantity), 0) AS linked_pieces FROM shipments s "
    "JOIN purchase_orders po ON po.id = s.po_id "
    "LEFT JOIN shipment_cartons sc ON sc.shipment_id = s.id "
    "LEFT JOIN cartons c ON c.id = sc.carton_id "
    "WHERE s.status != 'cancelled' GROUP BY s.id ORDER BY s.ship_date, s.code",
    "lc-milestone-value-by-month | LC milestone value falling due by month and status | SELECT "
    "strftime('%Y-%m', due_date) AS due_month, status, COUNT(*) AS milestones, "
    "SUM(amount_cents) AS amount_cents FROM lc_milestones "
    "GROUP BY due_month, status ORDER BY due_month, status",
    "chemical-restriction-by-applies | Active chemical restrictions by application | SELECT "
    "applies_to, unit, COUNT(*) AS restrictions, "
    "dec_round(dec_min(limit_value), 4) AS tightest_limit FROM chemical_restrictions "
    "WHERE status = 'active' GROUP BY applies_to, unit ORDER BY restrictions DESC",
    "booking-transit-by-carrier | Booked transit days from ETD to ETA by carrier | SELECT "
    "carrier, method, COUNT(*) AS bookings, "
    "dec_avg(CAST(julianday(eta) - julianday(etd) AS INTEGER), 1) AS avg_transit_days, "
    "MIN(etd) AS next_etd FROM shipment_bookings "
    "WHERE status NOT IN ('cancelled','arrived') AND eta != '' AND etd != '' "
    "GROUP BY carrier, method ORDER BY avg_transit_days DESC",
    "freight-transit-by-carrier | Active freight quote transit and rate by carrier | SELECT "
    "carrier, method, COUNT(*) AS quotes, "
    "dec_avg(transit_days, 1) AS avg_transit_days, "
    "MIN(rate_cents_per_cbm) AS cheapest_rate_cents, "
    "MAX(rate_cents_per_cbm) AS dearest_rate_cents FROM freight_quotes "
    "WHERE status = 'active' AND valid_until >= :as_of "
    "GROUP BY carrier, method ORDER BY cheapest_rate_cents",
    "label-void-rate-by-kind | Label batches voided share by label kind | SELECT "
    "kind, COUNT(*) AS batches, SUM(label_count) AS labels, "
    "SUM(CASE WHEN status = 'void' THEN 1 ELSE 0 END) AS void_batches, "
    + rt.pct(
        "SUM(CASE WHEN status = 'void' THEN label_count ELSE 0 END)",
        "SUM(label_count)",
        "void_label_pct",
    )
    + "FROM label_batches "
    "GROUP BY kind ORDER BY void_label_pct DESC",
    "barcode-size-coverage-by-style | Barcode assignments by style colour and size count | SELECT "
    "s.code AS style, ba.colour, COUNT(*) AS assignments, "
    "COUNT(DISTINCT ba.size) AS sizes FROM barcode_assignments ba "
    "JOIN styles s ON s.id = ba.style_id WHERE ba.status = 'active' "
    "GROUP BY s.code, ba.colour ORDER BY assignments DESC",
    "wash-shrinkage-vs-target | Wash batch shrinkage against recipe target by process | SELECT "
    "wr.process, COUNT(*) AS batches, "
    "dec_avg(wb.shrinkage_bp, 0) AS avg_shrinkage_bp, "
    "dec_avg(wr.target_shrinkage_bp, 0) AS avg_target_bp, "
    "SUM(CASE WHEN wb.shrinkage_bp > wr.target_shrinkage_bp THEN 1 ELSE 0 END) "
    "AS over_target FROM wash_batches wb JOIN wash_recipes wr ON wr.id = wb.recipe_id "
    "WHERE wb.status = 'done' GROUP BY wr.process ORDER BY over_target DESC",
    "machine-line-coverage | Machines by line and kind against line operators | SELECT "
    "sl.code AS line, sl.operators, m.kind, COUNT(m.id) AS machines "
    "FROM sewing_lines sl LEFT JOIN machines m ON m.line_id = sl.id "
    "AND m.status = 'active' GROUP BY sl.id, m.kind ORDER BY sl.code, machines DESC",
    "maintenance-downtime-cost-by-machine | "
    "Maintenance downtime and cost by machine | SELECT "
    + rt.MACHINE_JOB_COUNT
    + "SUM(mj.downtime_minutes) AS downtime_minutes, SUM(mj.cost_cents) AS cost_cents, "
    "SUM(CASE WHEN mj.kind = 'breakdown' THEN 1 ELSE 0 END) AS breakdowns "
    + rt.MACHINE_JOB_FROM
    + "GROUP BY m.id ORDER BY downtime_minutes DESC",
)
