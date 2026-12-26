"""Floor-flow reports: cutting, bundles, lines, finishing, packing.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
each report answers one supervisor question from recorded cut plans,
bundles, production entries, finishing entries and cartons, with the
as-of date bound so a past week reproduces exactly.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

FLOOR_FLOW_REPORTS: tuple[Report, ...] = (
    reports(
        "cut-plan-plies-by-status | Cut plans, plies and marker length by plan status | "
        "SELECT status, COUNT(*) AS cut_plans, SUM(plies) AS plies, "
        "SUM(planned_qty) AS planned_qty, dec_round(dec_avg(marker_length_m), 2) "
        "AS avg_marker_m, dec_round(dec_avg(efficiency_bp), 0) AS avg_efficiency_bp "
        "FROM cut_plans GROUP BY status ORDER BY status",
        "cut-fabric-metres-by-order | Marker metres committed to cutting by order | "
        "SELECT po.code AS po, COUNT(cp.id) AS cut_plans, "
        "dec_round(dec_sum(dec_mul(cp.marker_length_m, cp.plies)), 2) AS fabric_metres, "
        "SUM(cp.planned_qty) AS planned_qty "
        + rt.CUTPLAN_ORDER_FROM
        + "WHERE cp.status != 'cancelled' GROUP BY po.code ORDER BY fabric_metres DESC, po",
        "bundle-pieces-by-cut-plan-stage | Bundle pieces by cut plan and stage | "
        "SELECT cp.code AS cut_plan, b.stage, COUNT(*) AS bundles, "
        "SUM(b.quantity) AS pieces, dec_round(dec_avg(b.quantity), 2) AS avg_bundle_size "
        + rt.BUNDLE_CUTPLAN_FROM
        + "GROUP BY cp.code, b.stage ORDER BY cp.code, b.stage",
        "bundle-size-spread-by-colour | Bundle size spread by colour | "
        "SELECT colour, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
        "MIN(quantity) AS smallest_bundle, MAX(quantity) AS largest_bundle, "
        "dec_round(dec_avg(quantity), 2) AS avg_bundle_size FROM bundles "
        "WHERE status != 'shipped' GROUP BY colour ORDER BY pieces DESC, colour",
        "wip-pieces-by-order-stage | Open WIP pieces by order and bundle stage | "
        "SELECT po.code AS po, b.stage, COUNT(*) AS bundles, SUM(b.quantity) AS pieces "
        + rt.BUNDLE_CUTPLAN_FROM
        + "JOIN purchase_orders po ON po.id = cp.po_id "
        "WHERE b.status IN ('open', 'rework') GROUP BY po.code, b.stage "
        "ORDER BY po.code, b.stage",
        "cut-plans-without-bundles | Cutting or cut plans with no bundles launched | "
        "SELECT po.code AS po, cp.code AS cut_plan, cp.status, cp.planned_qty, "
        "po.ship_date, CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) "
        "AS days_to_ship " + rt.CUTPLAN_ORDER_FROM + "LEFT JOIN bundles b ON b.cut_plan_id = cp.id "
        "WHERE cp.status IN ('cutting', 'cut') AND b.id IS NULL "
        "ORDER BY po.ship_date, cp.code",
    )
    + reports(
        "line-roster-cover | Declared operators against active roster by line | "
        "SELECT sl.code AS line, sl.status, sl.operators AS declared_operators, "
        "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS active_roster, "
        "sl.operators - SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) "
        "AS roster_gap, dec_round(dec_avg(CASE WHEN lo.status = 'active' "
        "THEN lo.efficiency_bp END), 0) AS avg_efficiency_bp "
        + rt.LINE_ROSTER_FROM
        + "GROUP BY sl.code, sl.status, sl.operators "
        "ORDER BY roster_gap DESC, line",
        "operator-efficiency-spread-by-line | Active operator efficiency spread by line | "
        "SELECT sl.code AS line, COUNT(*) AS operators, MIN(lo.efficiency_bp) "
        "AS lowest_efficiency_bp, MAX(lo.efficiency_bp) AS highest_efficiency_bp, "
        "dec_round(dec_avg(lo.efficiency_bp), 0) AS avg_efficiency_bp "
        "FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id "
        "WHERE lo.status = 'active' GROUP BY sl.code ORDER BY line",
        "production-pieces-per-operator-hour | Produced pieces per operator hour by line | "
        "SELECT sl.code AS line, COUNT(*) AS entries, SUM(pe.produced) AS produced, "
        "SUM(pe.operators_present) AS operator_hours, "
        "dec_round(dec_div(SUM(pe.produced), SUM(pe.operators_present)), 2) "
        "AS pieces_per_operator_hour "
        + rt.PRODUCTION_LINE_FROM
        + "GROUP BY sl.code ORDER BY pieces_per_operator_hour DESC, line",
        "production-defect-bp-by-order-line | Production defect rate by order and line | "
        "SELECT po.code AS po, sl.code AS line, SUM(pe.produced) AS produced, "
        "SUM(pe.defects) AS defects, dec_round(dec_div(SUM(pe.defects) * 10000, "
        "SUM(pe.produced)), 0) AS defect_bp "
        + rt.PRODUCTION_LINE_FROM
        + "JOIN purchase_orders po ON po.id = pe.po_id "
        "GROUP BY po.code, sl.code ORDER BY defect_bp DESC, po, line",
        "line-output-last-7-days | Line output in the seven days to as-of | "
        "SELECT sl.code AS line, SUM(pe.produced) AS produced, "
        "SUM(pe.defects) AS defects, COUNT(DISTINCT pe.entry_date) AS recording_days, "
        "MAX(pe.entry_date) AS latest_entry "
        + rt.PRODUCTION_LINE_FROM
        + "WHERE pe.entry_date > date(:as_of, '-7 days') AND pe.entry_date <= :as_of "
        "GROUP BY sl.code ORDER BY produced DESC, line",
        "operation-grade-mix-by-machine | Operation bulletin mix by machine and grade | "
        "SELECT machine, grade, COUNT(*) AS operations, "
        "COUNT(DISTINCT style_id) AS styles, dec_round(dec_sum(smv_minutes), 2) "
        "AS total_smv_minutes, dec_round(dec_avg(smv_minutes), 2) AS avg_smv_minutes "
        "FROM operations GROUP BY machine, grade ORDER BY machine, grade",
    )
    + reports(
        "finishing-open-age-by-process | Open finishing work and its age by process | "
        "SELECT process, COUNT(*) AS entries, SUM(quantity) AS quantity, "
        "SUM(defects) AS defects, MIN(entry_date) AS oldest_entry, "
        "MAX(CAST(julianday(:as_of) - julianday(entry_date) AS INTEGER)) "
        "AS oldest_age_days FROM finishing_entries "
        "WHERE status IN ('open', 'rework') GROUP BY process "
        "ORDER BY oldest_age_days DESC, process",
        "finishing-good-pieces-by-order-process | Good finishing pieces by order and process | "
        "SELECT po.code AS po, fe.process, SUM(fe.quantity) AS quantity, "
        "SUM(fe.defects) AS defects, SUM(fe.quantity - fe.defects) AS good_pieces, "
        "dec_round(dec_div(SUM(fe.defects) * 10000, SUM(fe.quantity)), 0) AS defect_bp "
        + rt.FINISHING_ORDER_FROM
        + "GROUP BY po.code, fe.process ORDER BY po.code, fe.process",
        "carton-pieces-per-kg-by-status | Packed pieces per gross kilogram by carton status | "
        "SELECT status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
        "dec_round(dec_sum(gross_weight_kg), 2) AS gross_kg, "
        "dec_round(dec_div(SUM(quantity), dec_sum(gross_weight_kg)), 2) "
        "AS pieces_per_kg FROM cartons WHERE gross_weight_kg COLLATE DEC > '0' "
        "GROUP BY status ORDER BY status",
        "cartons-held-by-order-colour | Held cartons by order and colour | "
        "SELECT po.code AS po, c.colour, COUNT(*) AS cartons, "
        "SUM(c.quantity) AS pieces, dec_round(dec_sum(c.gross_weight_kg), 2) "
        "AS gross_kg "
        + rt.CARTON_ORDER_FROM
        + "WHERE c.status = 'held' GROUP BY po.code, c.colour ORDER BY po.code, c.colour",
        declared_sql(
            "packing-pieces-remaining-by-order | Unpacked pieces remaining on open orders | "
            "SELECT po.code AS po, po.quantity AS ordered_pieces, "
            "COALESCE(SUM(c.quantity), 0) AS packed_pieces, "
            "po.quantity - COALESCE(SUM(c.quantity), 0) AS remaining_pieces, "
            "COUNT(c.id) AS cartons FROM purchase_orders po "
            "LEFT JOIN cartons c ON c.po_id = po.id AND c.status != 'held' ",
            rt.CONFIRMED_ORDER_WHERE,
            "GROUP BY po.code, po.quantity HAVING remaining_pieces > 0 "
            "ORDER BY remaining_pieces DESC, po",
        ),
        "cartons-labelled-unshipped-by-order | Labelled cartons awaiting shipment by order | "
        "SELECT po.code AS po, COUNT(*) AS cartons, SUM(c.quantity) AS pieces, "
        "dec_round(dec_sum(c.gross_weight_kg), 2) AS gross_kg, po.ship_date, "
        "CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship "
        + rt.CARTON_ORDER_FROM
        + "WHERE c.status = 'labelled' GROUP BY po.code, po.ship_date "
        "ORDER BY po.ship_date, po.code",
    )
    + reports(
        "bundles-complete-awaiting-ship-by-order | Complete bundles awaiting shipment by order | "
        "SELECT po.code AS po, COUNT(*) AS bundles, SUM(b.quantity) AS pieces, "
        "MIN(date(b.created_at)) AS oldest_bundle "
        + rt.BUNDLE_CUTPLAN_FROM
        + "JOIN purchase_orders po ON po.id = cp.po_id WHERE b.status = 'complete' "
        "GROUP BY po.code ORDER BY oldest_bundle, po.code",
        "lines-not-active-roster | Idle or maintenance lines and their active roster | "
        "SELECT sl.code AS line, sl.status, sl.operators AS declared_operators, "
        "SUM(CASE WHEN lo.status = 'active' THEN 1 ELSE 0 END) AS active_roster "
        + rt.LINE_ROSTER_FROM
        + "WHERE sl.status != 'active' "
        "GROUP BY sl.code, sl.status, sl.operators "
        "ORDER BY sl.code",
        "production-zero-output-entries-by-line | Zero-output production entries by line | "
        "SELECT sl.code AS line, COUNT(*) AS entries, "
        "SUM(pe.operators_present) AS operator_hours, MIN(pe.entry_date) AS first_entry, "
        "MAX(pe.entry_date) AS latest_entry "
        + rt.PRODUCTION_LINE_FROM
        + "WHERE pe.produced = 0 GROUP BY sl.code ORDER BY entries DESC, line",
        "finishing-status-by-process-month | Finishing entries by process, status and month | "
        "SELECT process, status, strftime('%Y-%m', entry_date) AS entry_month, "
        "COUNT(*) AS entries, SUM(quantity) AS quantity, SUM(defects) AS defects "
        "FROM finishing_entries GROUP BY process, status, entry_month "
        "ORDER BY entry_month, process, status",
        "machine-count-by-line-kind | Machines by line and kind | "
        "SELECT COALESCE(sl.code, 'unassigned') AS line, m.kind, COUNT(*) AS machines, "
        "SUM(CASE WHEN m.status = 'active' THEN 1 ELSE 0 END) AS active_machines, "
        "MIN(m.installed_date) AS oldest_installed FROM machines m "
        "LEFT JOIN sewing_lines sl ON sl.id = m.line_id "
        "GROUP BY line, m.kind ORDER BY line, m.kind",
        "labels-applied-share-by-order | Applied labels as a share of order quantity | "
        "SELECT po.code AS po, SUM(CASE WHEN lb.status = 'applied' "
        "THEN lb.label_count ELSE 0 END) AS applied_labels, "
        "SUM(lb.label_count) AS total_labels, po.quantity AS ordered_pieces, "
        "dec_round(dec_div(SUM(CASE WHEN lb.status = 'applied' THEN lb.label_count "
        "ELSE 0 END) * 10000, po.quantity), 0) AS applied_bp "
        "FROM label_batches lb JOIN purchase_orders po ON po.id = lb.po_id "
        "WHERE lb.status != 'void' GROUP BY po.code, po.quantity ORDER BY po.code",
    )
)
