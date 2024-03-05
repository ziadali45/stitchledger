"""Insight reports: declared SQL rows over one shared runner.

Each report is a row (name, description, literal set-based SQL with named
``:as_of`` / ``:limit`` parameters). Adding a report is adding a row, not
copying a handler. Queries aggregate in SQL; Python only shapes the rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from stitchledger.errors import unusable
from stitchledger.store import Session


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    sql: str


REPORTS: tuple[Report, ...] = (
    Report(
        "orders-by-status",
        "Purchase orders and value by status",
        "SELECT status, COUNT(*) AS orders, SUM(quantity) AS pieces,"
        " SUM(quantity * unit_price_cents) AS value_cents"
        " FROM purchase_orders GROUP BY status ORDER BY status",
    ),
    Report(
        "buyer-order-book",
        "Open order value by buyer",
        "SELECT b.code AS buyer, COUNT(po.id) AS orders,"
        " SUM(po.quantity) AS pieces,"
        " SUM(po.quantity * po.unit_price_cents) AS value_cents"
        " FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id"
        " WHERE po.status IN ('confirmed','in_production')"
        " GROUP BY b.code ORDER BY value_cents DESC LIMIT :limit",
    ),
    Report(
        "shipments-due",
        "Open orders by ship date from as-of",
        "SELECT code AS po, ship_date, quantity, status,"
        " CAST(julianday(ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship"
        " FROM purchase_orders WHERE status IN ('confirmed','in_production')"
        " ORDER BY ship_date LIMIT :limit",
    ),
    Report(
        "fabric-position",
        "Inspected and free metres by fabric and colour",
        "SELECT fabric_code, colour, COUNT(*) AS rolls,"
        " SUM(CAST(inspected_m AS REAL)) AS inspected_m,"
        " SUM(CAST(length_m AS REAL)) AS length_m"
        " FROM fabric_rolls WHERE status != 'rejected'"
        " GROUP BY fabric_code, colour ORDER BY fabric_code, colour LIMIT :limit",
    ),
    Report(
        "rolls-awaiting-inspection",
        "Received rolls not yet inspected",
        "SELECT code, fabric_code, colour, length_m, received_date"
        " FROM fabric_rolls WHERE status = 'received' ORDER BY received_date, code"
        " LIMIT :limit",
    ),
    Report(
        "reservations-held",
        "Held fabric reservations by order",
        "SELECT po.code AS po, COUNT(*) AS reservations,"
        " SUM(CAST(r.metres AS REAL)) AS held_m"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held' GROUP BY po.code ORDER BY held_m DESC LIMIT :limit",
    ),
    Report(
        "trim-low-stock",
        "Trim lines at or below a quantity threshold",
        "SELECT code, item_code, quantity, unit, status FROM trim_stock"
        " WHERE status != 'exhausted' ORDER BY quantity, code LIMIT :limit",
    ),
    Report(
        "cutting-progress",
        "Planned versus bundled pieces by order",
        "SELECT po.code AS po, SUM(cp.planned_qty) AS planned,"
        " COALESCE(SUM(b.quantity), 0) AS bundled"
        " FROM cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id"
        " LEFT JOIN bundles b ON b.cut_plan_id = cp.id"
        " WHERE cp.status != 'cancelled' GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    Report(
        "wip-by-stage",
        "Bundle pieces waiting at each stage",
        "SELECT stage, COUNT(*) AS bundles, SUM(quantity) AS pieces"
        " FROM bundles WHERE status IN ('open','rework','complete')"
        " GROUP BY stage ORDER BY pieces DESC",
    ),
    Report(
        "line-output",
        "Produced and defects by sewing line, recent first",
        "SELECT sl.code AS line, pe.entry_date, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " GROUP BY sl.code, pe.entry_date ORDER BY pe.entry_date DESC, sl.code"
        " LIMIT :limit",
    ),
    Report(
        "dhu-by-line",
        "Defects per hundred units by line",
        "SELECT sl.code AS line, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects,"
        " ROUND(SUM(pe.defects) * 100.0 / NULLIF(SUM(pe.produced), 0), 2) AS dhu"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " GROUP BY sl.code ORDER BY dhu DESC LIMIT :limit",
    ),
    Report(
        "operator-skill-mix",
        "Operators by skill grade and line",
        "SELECT sl.code AS line, lo.skill_grade, COUNT(*) AS operators,"
        " ROUND(AVG(lo.efficiency_bp) / 100.0, 1) AS avg_efficiency_pct"
        " FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE lo.status = 'active' GROUP BY sl.code, lo.skill_grade"
        " ORDER BY sl.code, lo.skill_grade LIMIT :limit",
    ),
    Report(
        "inspection-results",
        "Inspection outcomes by kind",
        "SELECT kind, result, COUNT(*) AS inspections,"
        " SUM(defects_found) AS defects FROM inspections"
        " GROUP BY kind, result ORDER BY kind, result",
    ),
    Report(
        "defect-pareto",
        "Defect counts by code across inspections",
        "SELECT defect_code, category, SUM(count) AS total FROM defect_records"
        " GROUP BY defect_code, category ORDER BY total DESC LIMIT :limit",
    ),
    Report(
        "rework-open",
        "Open rework orders oldest first",
        "SELECT code, defect_code, quantity, status, opened_date,"
        " CAST(julianday(:as_of) - julianday(opened_date) AS INTEGER) AS age_days"
        " FROM rework_orders WHERE status IN ('open','in_progress')"
        " ORDER BY opened_date LIMIT :limit",
    ),
    Report(
        "packed-by-order",
        "Packed carton pieces by order",
        "SELECT po.code AS po, COUNT(*) AS cartons, SUM(c.quantity) AS pieces,"
        " SUM(CAST(c.gross_weight_kg AS REAL)) AS gross_kg"
        " FROM cartons c JOIN purchase_orders po ON po.id = c.po_id"
        " WHERE c.status != 'held' GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    Report(
        "shipment-schedule",
        "Booked and moving shipments",
        "SELECT s.code AS shipment, po.code AS po, s.ship_date, s.method,"
        " s.quantity, s.status FROM shipments s"
        " JOIN purchase_orders po ON po.id = s.po_id"
        " WHERE s.status IN ('booked','loaded','in_transit')"
        " ORDER BY s.ship_date LIMIT :limit",
    ),
    Report(
        "invoice-ageing",
        "Outstanding invoices by due bucket",
        "SELECT CASE WHEN julianday(:as_of) - julianday(due_date) <= 0 THEN 'current'"
        " WHEN julianday(:as_of) - julianday(due_date) <= 30 THEN '1_30'"
        " WHEN julianday(:as_of) - julianday(due_date) <= 60 THEN '31_60'"
        " ELSE 'over_60' END AS bucket, COUNT(*) AS invoices,"
        " SUM(amount_cents - paid_cents) AS outstanding_cents"
        " FROM invoices WHERE status IN ('issued','part_paid','overdue')"
        " GROUP BY bucket ORDER BY bucket",
    ),
    Report(
        "certificates-expiring",
        "Certificates expiring within 90 days of as-of",
        "SELECT code, kind, issuer, expiry_date, status,"
        " CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER) AS days_left"
        " FROM certificates WHERE status IN ('valid','expiring')"
        " AND julianday(expiry_date) - julianday(:as_of) <= 90"
        " ORDER BY expiry_date LIMIT :limit",
    ),
    Report(
        "tna-overdue",
        "Pending TNA tasks past planned date",
        "SELECT po.code AS po, t.name AS task, t.owner, t.planned_date, t.status,"
        " CAST(julianday(:as_of) - julianday(t.planned_date) AS INTEGER) AS days_overdue"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.status IN ('pending','blocked') AND t.planned_date < :as_of"
        " ORDER BY t.planned_date LIMIT :limit",
    ),
    Report(
        "audit-findings-open",
        "Open compliance findings by severity",
        "SELECT severity, category, COUNT(*) AS findings FROM audit_findings"
        " WHERE status != 'closed' GROUP BY severity, category"
        " ORDER BY severity, category",
    ),
    Report(
        "style-smv",
        "Styles by SMV with operation count",
        "SELECT st.code AS style, st.category, st.smv_minutes,"
        " COUNT(op.id) AS operations FROM styles st"
        " LEFT JOIN operations op ON op.style_id = st.id"
        " GROUP BY st.code, st.category, st.smv_minutes"
        " ORDER BY CAST(st.smv_minutes AS REAL) DESC LIMIT :limit",
    ),
    Report(
        "audit-activity",
        "Audit rows by actor and action (all time)",
        "SELECT actor, action, COUNT(*) AS events FROM audit_log"
        " GROUP BY actor, action ORDER BY events DESC LIMIT :limit",
    ),
    Report(
        "bundle-shortages",
        "Bundles marked short by colour and size",
        "SELECT colour, size, COUNT(*) AS bundles, SUM(quantity) AS pieces"
        " FROM bundles WHERE status = 'short'"
        " GROUP BY colour, size ORDER BY pieces DESC LIMIT :limit",
    ),
)

BY_NAME: dict[str, Report] = {report.name: report for report in REPORTS}


def list_reports() -> dict[str, object]:
    rows = [{"name": report.name, "description": report.description} for report in REPORTS]
    return {"total": len(rows), "rows": rows}


def run_report(session: Session, name: str, *, as_of: date, limit: int = 50) -> dict[str, object]:
    report = BY_NAME.get(name)
    if report is None:
        raise unusable("unknown_report", f"unknown report {name!r}", report=name)
    if not 1 <= limit <= 500:
        raise unusable("out_of_range", "limit must be between 1 and 500", field="limit")
    rows = session.fetchall(report.sql, {"as_of": as_of.isoformat(), "limit": limit})
    return {
        "report": name,
        "description": report.description,
        "as_of": as_of.isoformat(),
        "total": len(rows),
        "rows": rows,
    }
