"""Floor-flow reports: cutting, bundles, lines, finishing, packing.

Declared SQL rows over the shared runner in :mod:`stitchledger.insights`;
each report answers one supervisor question from recorded cut plans,
bundles, production entries, finishing entries and cartons, with the
as-of date bound so a past week reproduces exactly.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports

FLOOR_FLOW_REPORTS: tuple[Report, ...] = reports(
    "cut-plan-plies-by-status | Cut plans, plies and marker length by plan status | "
    "SELECT status, COUNT(*) AS cut_plans, SUM(plies) AS plies, "
    "SUM(planned_qty) AS planned_qty, dec_round(dec_avg(marker_length_m), 2) "
    "AS avg_marker_m, dec_round(dec_avg(efficiency_bp), 0) AS avg_efficiency_bp "
    "FROM cut_plans GROUP BY status ORDER BY status",
    "cut-fabric-metres-by-order | Marker metres committed to cutting by order | "
    "SELECT po.code AS po, COUNT(cp.id) AS cut_plans, "
    "dec_round(dec_sum(dec_mul(cp.marker_length_m, cp.plies)), 2) AS fabric_metres, "
    "SUM(cp.planned_qty) AS planned_qty " + rt.CUTPLAN_ORDER_FROM +
    "WHERE cp.status != 'cancelled' GROUP BY po.code ORDER BY fabric_metres DESC, po",
    "bundle-pieces-by-cut-plan-stage | Bundle pieces by cut plan and stage | "
    "SELECT cp.code AS cut_plan, b.stage, COUNT(*) AS bundles, "
    "SUM(b.quantity) AS pieces, dec_round(dec_avg(b.quantity), 2) AS avg_bundle_size "
    + rt.BUNDLE_CUTPLAN_FROM +
    "GROUP BY cp.code, b.stage ORDER BY cp.code, b.stage",
    "bundle-size-spread-by-colour | Bundle size spread by colour | "
    "SELECT colour, COUNT(*) AS bundles, SUM(quantity) AS pieces, "
    "MIN(quantity) AS smallest_bundle, MAX(quantity) AS largest_bundle, "
    "dec_round(dec_avg(quantity), 2) AS avg_bundle_size FROM bundles "
    "WHERE status != 'shipped' GROUP BY colour ORDER BY pieces DESC, colour",
    "wip-pieces-by-order-stage | Open WIP pieces by order and bundle stage | "
    "SELECT po.code AS po, b.stage, COUNT(*) AS bundles, SUM(b.quantity) AS pieces "
    + rt.BUNDLE_CUTPLAN_FROM + "JOIN purchase_orders po ON po.id = cp.po_id "
    "WHERE b.status IN ('open', 'rework') GROUP BY po.code, b.stage "
    "ORDER BY po.code, b.stage",
    "cut-plans-without-bundles | Cutting or cut plans with no bundles launched | "
    "SELECT po.code AS po, cp.code AS cut_plan, cp.status, cp.planned_qty, "
    "po.ship_date, CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) "
    "AS days_to_ship " + rt.CUTPLAN_ORDER_FROM +
    "LEFT JOIN bundles b ON b.cut_plan_id = cp.id "
    "WHERE cp.status IN ('cutting', 'cut') AND b.id IS NULL "
    "ORDER BY po.ship_date, cp.code",
)
