"""Planning insight reports: TNA risk, capacity load, shipment windows.

The weekly planning questions over recorded orders: which orders
carry overdue or blocked milestones into their ship window, how
much booked standard-minute load the open order book represents
against line capacity, and which booking cutoffs bind first.
Percents divide in exact Decimal through the shared fragments.
"""

from __future__ import annotations

from stitchledger import report_types as rt
from stitchledger.report_types import Report, reports
from stitchledger.sql_fragments import declared_sql

PLANNING_REPORTS: tuple[Report, ...] = ( reports(
        "plan-tna-order-risk | Milestone completion and overdue load by open order | SELECT "
        "po.code AS po, po.ship_date, "
        "CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship, "
        "COUNT(t.id) AS tasks, "
        "SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END) AS done, "
        "SUM(CASE WHEN t.status IN ('pending','blocked') AND t.planned_date < :as_of "
        "THEN 1 ELSE 0 END) AS overdue, "
        "SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked, "
        + rt.pct(
            "SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END)", "COUNT(t.id)", "completion_pct"
        )
        + "FROM purchase_orders po JOIN tna_tasks t ON t.po_id = po.id "
        "WHERE po.status IN ('confirmed','in_production') "
        "GROUP BY po.id ORDER BY overdue DESC, po.ship_date, po.code",
        "plan-tna-overdue-ageing | Open milestones bucketed by days overdue | SELECT "
        "CASE WHEN planned_date >= :as_of THEN 'not_due' "
        "WHEN julianday(:as_of) - julianday(planned_date) <= 7 THEN '1-7d_overdue' "
        "WHEN julianday(:as_of) - julianday(planned_date) <= 30 THEN '8-30d_overdue' "
        "ELSE '31d+_overdue' END AS age_bucket, COUNT(*) AS tasks, "
        "COUNT(DISTINCT po_id) AS orders FROM tna_tasks "
        "WHERE status IN ('pending','blocked') GROUP BY age_bucket ORDER BY age_bucket",
        "plan-tna-owner-risk | Open, overdue and blocked milestones by owner | SELECT "
        "CASE WHEN owner = '' THEN 'unassigned' ELSE owner END AS owner, "
        "SUM(CASE WHEN status IN ('pending','blocked') THEN 1 ELSE 0 END) AS open_tasks, "
        "SUM(CASE WHEN status IN ('pending','blocked') AND planned_date < :as_of "
        "THEN 1 ELSE 0 END) AS overdue, "
        "SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked, "
        + rt.pct( "SUM(CASE WHEN status IN ('pending','blocked') AND planned_date < :as_of "
            "THEN 1 ELSE 0 END)",
            "SUM(CASE WHEN status IN ('pending','blocked') THEN 1 ELSE 0 END)",
            "overdue_pct",
            zero=True,
        )
        + "FROM tna_tasks GROUP BY owner ORDER BY overdue DESC, owner",
        "plan-tna-due-horizon | Open milestones by due horizon from as-of | SELECT "
        "CASE WHEN planned_date < :as_of THEN 'overdue' "
        "WHEN julianday(planned_date) - julianday(:as_of) <= 7 THEN 'due_7d' "
        "WHEN julianday(planned_date) - julianday(:as_of) <= 30 THEN 'due_30d' "
        "ELSE 'due_later' END AS horizon, COUNT(*) AS tasks, "
        "COUNT(DISTINCT po_id) AS orders FROM tna_tasks "
        "WHERE status IN ('pending','blocked') GROUP BY horizon ORDER BY horizon",
        "plan-tna-completion-by-status | Milestone completion by order status | SELECT "
        "po.status, COUNT(t.id) AS tasks, "
        "SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END) AS done, "
        "SUM(CASE WHEN t.status = 'waived' THEN 1 ELSE 0 END) AS waived, "
        + rt.pct(
            "SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END)", "COUNT(t.id)", "completion_pct"
        )
        + "FROM purchase_orders po JOIN tna_tasks t ON t.po_id = po.id "
        "GROUP BY po.status ORDER BY po.status",
        "plan-milestone-slip-by-name | Average done-milestone slip days by milestone | SELECT "
        "name, COUNT(*) AS done, "
        "dec_avg(CAST(julianday(done_date) - julianday(planned_date) AS INTEGER)) "
        "AS avg_slip_days, "
        "MAX(CAST(julianday(done_date) - julianday(planned_date) AS INTEGER)) "
        "AS worst_slip_days FROM tna_tasks "
        "WHERE status = 'done' AND done_date != '' "
        "GROUP BY name ORDER BY avg_slip_days COLLATE DEC DESC, name",
        "plan-order-lead-window | Open order lead window and days to ship | SELECT "
        "po.code AS po, po.order_date, po.ship_date, "
        "CAST(julianday(po.ship_date) - julianday(po.order_date) AS INTEGER) AS lead_days, "
        "CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship, "
        "po.quantity, po.quantity * po.unit_price_cents AS value_cents "
        "FROM purchase_orders po WHERE po.status IN ('confirmed','in_production') "
        "ORDER BY po.ship_date, po.code",
        "plan-ship-horizon-load | Open order pieces and value by ship month | SELECT b.currency, "
        "substr(po.ship_date, 1, 7) AS ship_month, COUNT(*) AS orders, "
        "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
        "FROM purchase_orders po JOIN buyers b ON b.id=po.buyer_id WHERE po.status IN "
        "('confirmed','in_production') "
        "GROUP BY b.currency, ship_month ORDER BY ship_month",
        "plan-tna-blocked-age | Blocked milestones with days past planned date | SELECT "
        "po.code AS po, t.name, t.owner, t.planned_date, "
        "CAST(julianday(:as_of) - julianday(t.planned_date) AS INTEGER) AS days_past_planned "
        "FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id "
        "WHERE t.status = 'blocked' ORDER BY t.planned_date, po.code, t.name",
    )
    + reports(
        declared_sql(
            "plan-line-capacity-minutes | Active line capacity minutes and roster cover | SELECT "
        "sl.code AS line, sl.operators, sl.shift_minutes, "
        "sl.operators * sl.shift_minutes AS capacity_minutes, "
        "(SELECT COUNT(*) FROM line_operators lo WHERE lo.line_id = sl.id "
        "AND lo.status = 'active') AS roster, ",
        rt.pct( "(SELECT COUNT(*) FROM line_operators lo WHERE lo.line_id = sl.id "
            "AND lo.status = 'active')",
            "sl.operators",
            "roster_pct",
        )
        , "FROM sewing_lines sl WHERE sl.status = 'active' ORDER BY sl.code"),
        "plan-booked-minutes-by-style | Open-order booked standard minutes by style | SELECT "
        "s.code AS style, COUNT(po.id) AS orders, SUM(po.quantity) AS pieces, "
        "s.smv_minutes, dec_round(dec_sum(dec_mul(po.quantity, s.smv_minutes)), 1) "
        "AS booked_minutes FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
        "WHERE po.status IN ('confirmed','in_production') "
        "GROUP BY s.id ORDER BY booked_minutes COLLATE DEC DESC, s.code",
        "plan-capacity-cover-days | Booked minutes against daily line capacity | SELECT "
        "booked_minutes, daily_capacity_minutes, "
        "dec_round(dec_div(booked_minutes, daily_capacity_minutes), 2) AS cover_days "
        "FROM (SELECT COALESCE((SELECT dec_sum(dec_mul(po.quantity, s.smv_minutes)) "
        "FROM purchase_orders po JOIN styles s ON s.id = po.style_id "
        "WHERE po.status IN ('confirmed','in_production')), '0') AS booked_minutes, "
        "COALESCE((SELECT SUM(operators * shift_minutes) FROM sewing_lines "
        "WHERE status = 'active'), 0) AS daily_capacity_minutes)",
        "plan-production-pace-by-line | Produced pace and defect share by line | SELECT "
        "sl.code AS line, COUNT(pe.id) AS entries, SUM(pe.produced) AS produced, "
        "SUM(pe.defects) AS defects, dec_avg(pe.produced) AS avg_produced_per_entry, "
        + rt.pct("SUM(pe.defects)", "SUM(pe.produced)", "defect_pct")
        + "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
        "GROUP BY sl.id ORDER BY produced DESC, sl.code",
        "plan-booking-window-by-carrier | Open booking windows and near cutoffs by carrier | "
        "SELECT carrier, COUNT(*) AS bookings, "
        "SUM(CASE WHEN julianday(cutoff_date) - julianday(:as_of) BETWEEN 0 AND 7 "
        "THEN 1 ELSE 0 END) AS cutoff_7d, MIN(cutoff_date) AS earliest_cutoff, "
        "MAX(eta) AS latest_eta FROM shipment_bookings "
        "WHERE status IN ('booked','confirmed','loaded') "
        "GROUP BY carrier ORDER BY earliest_cutoff, carrier",
        "plan-booking-cutoff-slack | Open booking cutoff and transit slack by order | SELECT "
        "po.code AS po, bk.carrier, bk.cutoff_date, bk.etd, bk.eta, "
        "CAST(julianday(bk.cutoff_date) - julianday(:as_of) AS INTEGER) AS days_to_cutoff, "
        "CAST(julianday(bk.etd) - julianday(bk.cutoff_date) AS INTEGER) AS cutoff_to_etd_days, "
        "CAST(julianday(bk.eta) - julianday(bk.etd) AS INTEGER) AS transit_days "
        "FROM shipment_bookings bk JOIN purchase_orders po ON po.id = bk.po_id "
        "WHERE bk.status IN ('booked','confirmed','loaded') "
        "ORDER BY bk.cutoff_date, po.code",
        "plan-shipment-consolidation-load | Shipments, pieces and cartons by sailing day | "
        "SELECT ship_date, method, COUNT(*) AS shipments, "
        "COUNT(DISTINCT po_id) AS orders, SUM(quantity) AS pieces, "
        "SUM(carton_count) AS cartons FROM (SELECT sh.ship_date, sh.method, "
        "sh.po_id, sh.quantity, (SELECT COUNT(*) FROM shipment_cartons sc "
        "WHERE sc.shipment_id = sh.id) AS carton_count FROM shipments sh "
        "WHERE sh.status != 'cancelled') GROUP BY ship_date, method "
        "ORDER BY ship_date, method",
        declared_sql(
            "plan-order-shipment-cover | Packed and shipped cover against open orders | SELECT "
        "po.code AS po, po.quantity, "
        "COALESCE((SELECT SUM(c.quantity) FROM cartons c WHERE c.po_id = po.id "
        "AND c.status != 'held'), 0) AS packed_pieces, "
        "COALESCE((SELECT SUM(sh.quantity) FROM shipments sh WHERE sh.po_id = po.id "
        "AND sh.status != 'cancelled'), 0) AS shipped_pieces, ",
        rt.pct( "COALESCE((SELECT SUM(sh.quantity) FROM shipments sh WHERE sh.po_id = po.id "
            "AND sh.status != 'cancelled'), 0)",
            "po.quantity",
            "shipped_pct",
        )
        , "FROM purchase_orders po WHERE po.status IN ('confirmed','in_production') "
        "ORDER BY po.ship_date, po.code"),
        "plan-carton-readiness-by-status | Cartons, pieces and gross weight by status | SELECT "
        "status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
        "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg FROM cartons "
        "GROUP BY status ORDER BY status",
    )
)
