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

PLANNING_REPORTS: tuple[Report, ...] = reports(
    "plan-tna-order-risk | Milestone completion and overdue load by open order | SELECT "
    "po.code AS po, po.ship_date, "
    "CAST(julianday(po.ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship, "
    "COUNT(t.id) AS tasks, "
    "SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END) AS done, "
    "SUM(CASE WHEN t.status IN ('pending','blocked') AND t.planned_date < :as_of "
    "THEN 1 ELSE 0 END) AS overdue, "
    "SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked, "
    + rt.pct("SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END)", "COUNT(t.id)", "completion_pct")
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
    + rt.pct(
        "SUM(CASE WHEN status IN ('pending','blocked') AND planned_date < :as_of "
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
    + rt.pct("SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END)", "COUNT(t.id)", "completion_pct")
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
    "plan-ship-horizon-load | Open order pieces and value by ship month | SELECT "
    "substr(ship_date, 1, 7) AS ship_month, COUNT(*) AS orders, "
    "SUM(quantity) AS pieces, SUM(quantity * unit_price_cents) AS value_cents "
    "FROM purchase_orders WHERE status IN ('confirmed','in_production') "
    "GROUP BY ship_month ORDER BY ship_month",
    "plan-tna-blocked-age | Blocked milestones with days past planned date | SELECT "
    "po.code AS po, t.name, t.owner, t.planned_date, "
    "CAST(julianday(:as_of) - julianday(t.planned_date) AS INTEGER) AS days_past_planned "
    "FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id "
    "WHERE t.status = 'blocked' ORDER BY t.planned_date, po.code, t.name",
)
