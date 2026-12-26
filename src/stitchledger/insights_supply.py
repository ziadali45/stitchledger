"""Supply insight reports: fabric cover, shade depth and trim risk.

The buying questions a merchandiser asks weekly: how much inspected
fabric is actually unreserved, which shade lots are deep enough for
the next lay, which trim items will run out against open-order BOM
demand, and which suppliers' rolls keep arriving rejected. Decimal
metres aggregate through the exact dec_* functions, never floats.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

SUPPLY_REPORTS: tuple[Report, ...] = reports(
    "supply-roll-cover-by-fabric | Live roll length and inspected share by fabric | SELECT "
    "fabric_code, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "dec_round(dec_sum(inspected_m), 1) AS inspected_m, "
    + rt.pct("dec_sum(inspected_m)", "dec_sum(length_m)", "inspected_pct")
    + rt.LIVE_ROLL_FROM
    + "GROUP BY fabric_code ORDER BY length_m COLLATE DEC DESC, fabric_code",
    "supply-trim-reorder-risk | Low and exhausted trim items with stock value | SELECT "
    "code, item_code, quantity, unit, status, quantity * unit_cost_cents AS value_cents "
    "FROM trim_stock WHERE status IN ('low', 'exhausted') "
    "ORDER BY quantity, item_code",
    # Reserved orders pre-aggregate per shade lot: joining
    # reservations repeats each roll length once per reservation.
    "supply-shade-lot-depth | Rolls, metres and reserved orders by shade lot | SELECT "
    "fr.fabric_code, fr.shade_lot, COUNT(*) AS rolls, "
    "dec_round(dec_sum(fr.length_m), 1) AS length_m, "
    "COALESCE(ro.reserved_orders, 0) AS reserved_orders FROM fabric_rolls fr "
    "LEFT JOIN (SELECT fr2.fabric_code, fr2.shade_lot, COUNT(DISTINCT r.po_id) "
    "AS reserved_orders FROM fabric_rolls fr2 JOIN reservations r ON r.roll_id = fr2.id "
    "AND r.status IN ('held', 'issued') WHERE fr2.status NOT IN ('rejected', 'exhausted') "
    "AND fr2.shade_lot != '' GROUP BY fr2.fabric_code, fr2.shade_lot) ro "
    "ON ro.fabric_code = fr.fabric_code AND ro.shade_lot = fr.shade_lot "
    "WHERE fr.status NOT IN ('rejected', 'exhausted') AND fr.shade_lot != '' "
    "GROUP BY fr.fabric_code, fr.shade_lot, ro.reserved_orders "
    "ORDER BY length_m COLLATE DEC DESC, fr.fabric_code, fr.shade_lot",
    "supply-supplier-roll-mix | Roll metres and rejected share by supplier | SELECT "
    "supplier, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_rolls, "
    + rt.pct("SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END)", "COUNT(*)", "rejected_pct")
    + "FROM fabric_rolls WHERE supplier != '' GROUP BY supplier "
    "ORDER BY rejected_pct COLLATE DEC DESC, supplier",
    "supply-reservation-ageing | Held reservations by age bucket | SELECT "
    "CASE WHEN julianday(:as_of) - julianday(substr(created_at, 1, 10)) <= 7 THEN '0-7d' "
    "WHEN julianday(:as_of) - julianday(substr(created_at, 1, 10)) <= 30 THEN '8-30d' "
    "ELSE '31d+' END AS age_bucket, COUNT(*) AS reservations, "
    "dec_round(dec_sum(metres), 1) AS held_m FROM reservations WHERE status = 'held' "
    "GROUP BY age_bucket ORDER BY age_bucket",
    # Remnants pre-aggregate per source roll: joining remnants
    # directly repeats the roll length in the recovery denominator.
    "supply-remnant-recovery | Remnant metres as a share of source roll length | SELECT "
    "fr.fabric_code, SUM(rm.remnants) AS remnants, "
    "dec_round(dec_sum(rm.remnant_m), 1) AS remnant_m, "
    + rt.pct("dec_sum(rm.remnant_m)", "dec_sum(fr.length_m)", "recovery_pct")
    + "FROM (SELECT roll_id, COUNT(*) AS remnants, dec_sum(metres) AS remnant_m "
    "FROM remnants WHERE status = 'available' GROUP BY roll_id) rm "
    "JOIN fabric_rolls fr ON fr.id = rm.roll_id GROUP BY fr.fabric_code "
    "ORDER BY remnant_m COLLATE DEC DESC, fr.fabric_code",
    "supply-trim-dead-stock | Available trim untouched for over 180 days | SELECT "
    "code, item_code, quantity, unit, quantity * unit_cost_cents AS value_cents, "
    "CAST(julianday(:as_of) - julianday(substr(created_at, 1, 10)) AS INTEGER) AS age_days "
    "FROM trim_stock WHERE status = 'available' AND quantity > 0 "
    "AND julianday(:as_of) - julianday(substr(created_at, 1, 10)) > 180 "
    "ORDER BY value_cents DESC, item_code",
    "supply-roll-width-spread | Narrowest and widest live rolls by fabric | SELECT "
    "fabric_code, COUNT(*) AS rolls, dec_min(width_cm) AS min_width_cm, "
    "dec_max(width_cm) AS max_width_cm, "
    "dec_round(dec_sub(dec_max(width_cm), dec_min(width_cm)), 1) AS spread_cm "
    + rt.LIVE_ROLL_FROM
    + "GROUP BY fabric_code ORDER BY spread_cm COLLATE DEC DESC, fabric_code",
    "supply-roll-points-density | Inspection points per 100 metres by roll | SELECT "
    "code, fabric_code, points, length_m, "
    "dec_round(dec_div(points * 100, length_m), 2) AS points_per_100m "
    "FROM fabric_rolls WHERE points > 0 AND length_m COLLATE DEC > '0' "
    "ORDER BY points_per_100m COLLATE DEC DESC, code",
    "supply-unreserved-inspected | Inspected metres not yet reserved by fabric | SELECT "
    "fr.fabric_code, dec_round(dec_sum(fr.inspected_m), 1) AS inspected_m, "
    "dec_round(COALESCE((SELECT dec_sum(r.metres) FROM reservations r "
    "JOIN fabric_rolls rfr ON rfr.id = r.roll_id "
    "WHERE rfr.fabric_code = fr.fabric_code AND r.status IN ('held', 'issued')), '0'), 1) "
    "AS reserved_m FROM fabric_rolls fr "
    "WHERE fr.status IN ('inspected', 'reserved', 'issued') "
    "GROUP BY fr.fabric_code ORDER BY inspected_m COLLATE DEC DESC, fr.fabric_code",
    declared_sql(
        "supply-order-fabric-gap | BOM fabric need against "
        "reserved metres by order | SELECT "
        "po.code AS po, dec_round(dec_sum(dec_mul(bom.consumption, po.quantity)), 1) AS need_m, "
        "dec_round(COALESCE((SELECT dec_sum(r.metres) FROM reservations r "
        "WHERE r.po_id = po.id AND r.status IN ('held', 'issued')), '0'), 1) AS reserved_m "
        "FROM purchase_orders po JOIN bom_lines bom ON bom.style_id = po.style_id "
        "AND bom.item_kind = 'fabric' ",
        rt.CONFIRMED_ORDER_WHERE,
        "GROUP BY po.id ORDER BY po.code",
    ),
    "supply-trim-demand-cover | Open-order trim demand against stock on hand | SELECT "
    "bom.item_code, dec_round(dec_sum(dec_mul(bom.consumption, po.quantity)), 1) "
    "AS demand_units, COALESCE((SELECT SUM(ts.quantity) FROM trim_stock ts "
    "WHERE ts.item_code = bom.item_code AND ts.status != 'exhausted'), 0) AS stock_units "
    "FROM bom_lines bom JOIN purchase_orders po ON po.style_id = bom.style_id "
    "WHERE bom.item_kind = 'trim' AND po.status IN ('confirmed', 'in_production') "
    "GROUP BY bom.item_code ORDER BY bom.item_code",
    "supply-exhausted-roll-yield | Inspected share of exhausted roll length | SELECT "
    "fabric_code, COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m, "
    "dec_round(dec_sum(inspected_m), 1) AS inspected_m, "
    + rt.pct("dec_sum(inspected_m)", "dec_sum(length_m)", "inspected_pct")
    + "FROM fabric_rolls WHERE status = 'exhausted' "
    "GROUP BY fabric_code ORDER BY rolls DESC, fabric_code",
    "supply-rejected-rolls-by-colour | Rejected roll share by colour | SELECT "
    "colour, COUNT(*) AS rolls, "
    "SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_rolls, "
    + rt.pct("SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END)", "COUNT(*)", "rejected_pct")
    + "FROM fabric_rolls GROUP BY colour "
    "ORDER BY rejected_pct COLLATE DEC DESC, colour",
    "supply-reservation-release-rate | Released share of reservations by month | SELECT "
    "substr(created_at, 1, 7) AS created_month, COUNT(*) AS reservations, "
    "SUM(CASE WHEN status = 'released' THEN 1 ELSE 0 END) AS released, "
    + rt.pct("SUM(CASE WHEN status = 'released' THEN 1 ELSE 0 END)", "COUNT(*)", "released_pct")
    + "FROM reservations GROUP BY created_month ORDER BY created_month DESC",
)
