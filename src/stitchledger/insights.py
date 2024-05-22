"""Insight reports: declared SQL rows over one shared runner.

Each report is a row (name, description, literal set-based SQL with named
``:as_of`` / ``:limit`` parameters). Adding a report is adding a row, not
copying a handler. Queries aggregate in SQL; Python only shapes the rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.specs import ENTITIES
from stitchledger.store import Session


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    sql: str


R = Report

REPORTS: tuple[Report, ...] = (
    R(
        "orders-by-status",
        "Purchase orders and value by status",
        "SELECT status, COUNT(*) AS orders, SUM(quantity) AS pieces,"
        " SUM(quantity * unit_price_cents) AS value_cents"
        " FROM purchase_orders GROUP BY status ORDER BY status",
    ),
    R(
        "buyer-order-book",
        "Open order value by buyer",
        "SELECT b.code AS buyer, COUNT(po.id) AS orders,"
        " SUM(po.quantity) AS pieces,"
        " SUM(po.quantity * po.unit_price_cents) AS value_cents"
        " FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id"
        " WHERE po.status IN ('confirmed','in_production')"
        " GROUP BY b.code ORDER BY value_cents DESC LIMIT :limit",
    ),
    R(
        "shipments-due",
        "Open orders by ship date from as-of",
        "SELECT code AS po, ship_date, quantity, status,"
        " CAST(julianday(ship_date) - julianday(:as_of) AS INTEGER) AS days_to_ship"
        " FROM purchase_orders WHERE status IN ('confirmed','in_production')"
        " ORDER BY ship_date LIMIT :limit",
    ),
    R(
        "fabric-position",
        "Inspected and free metres by fabric and colour",
        "SELECT fabric_code, colour, COUNT(*) AS rolls,"
        " SUM(CAST(inspected_m AS REAL)) AS inspected_m,"
        " SUM(CAST(length_m AS REAL)) AS length_m"
        " FROM fabric_rolls WHERE status != 'rejected'"
        " GROUP BY fabric_code, colour ORDER BY fabric_code, colour LIMIT :limit",
    ),
    R(
        "rolls-awaiting-inspection",
        "Received rolls not yet inspected",
        "SELECT code, fabric_code, colour, length_m, received_date"
        " FROM fabric_rolls WHERE status = 'received' ORDER BY received_date, code"
        " LIMIT :limit",
    ),
    R(
        "reservations-held",
        "Held fabric reservations by order",
        "SELECT po.code AS po, COUNT(*) AS reservations,"
        " SUM(CAST(r.metres AS REAL)) AS held_m"
        " FROM reservations r JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status = 'held' GROUP BY po.code ORDER BY held_m DESC LIMIT :limit",
    ),
    R(
        "trim-low-stock",
        "Trim lines at or below a quantity threshold",
        "SELECT code, item_code, quantity, unit, status FROM trim_stock"
        " WHERE status != 'exhausted' ORDER BY quantity, code LIMIT :limit",
    ),
    R(
        "cutting-progress",
        "Planned versus bundled pieces by order",
        "SELECT po.code AS po, SUM(cp.planned_qty) AS planned,"
        " COALESCE(SUM(b.quantity), 0) AS bundled"
        " FROM cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id"
        " LEFT JOIN bundles b ON b.cut_plan_id = cp.id"
        " WHERE cp.status != 'cancelled' GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    R(
        "wip-by-stage",
        "Bundle pieces waiting at each stage",
        "SELECT stage, COUNT(*) AS bundles, SUM(quantity) AS pieces"
        " FROM bundles WHERE status IN ('open','rework','complete')"
        " GROUP BY stage ORDER BY pieces DESC",
    ),
    R(
        "line-output",
        "Produced and defects by sewing line, recent first",
        "SELECT sl.code AS line, pe.entry_date, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " GROUP BY sl.code, pe.entry_date ORDER BY pe.entry_date DESC, sl.code"
        " LIMIT :limit",
    ),
    R(
        "dhu-by-line",
        "Defects per hundred units by line",
        "SELECT sl.code AS line, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects,"
        " ROUND(SUM(pe.defects) * 100.0 / NULLIF(SUM(pe.produced), 0), 2) AS dhu"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " GROUP BY sl.code ORDER BY dhu DESC LIMIT :limit",
    ),
    R(
        "operator-skill-mix",
        "Operators by skill grade and line",
        "SELECT sl.code AS line, lo.skill_grade, COUNT(*) AS operators,"
        " ROUND(AVG(lo.efficiency_bp) / 100.0, 1) AS avg_efficiency_pct"
        " FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE lo.status = 'active' GROUP BY sl.code, lo.skill_grade"
        " ORDER BY sl.code, lo.skill_grade LIMIT :limit",
    ),
    R(
        "inspection-results",
        "Inspection outcomes by kind",
        "SELECT kind, result, COUNT(*) AS inspections,"
        " SUM(defects_found) AS defects FROM inspections"
        " GROUP BY kind, result ORDER BY kind, result",
    ),
    R(
        "defect-pareto",
        "Defect counts by code across inspections",
        "SELECT defect_code, category, SUM(count) AS total FROM defect_records"
        " GROUP BY defect_code, category ORDER BY total DESC LIMIT :limit",
    ),
    R(
        "rework-open",
        "Open rework orders oldest first",
        "SELECT code, defect_code, quantity, status, opened_date,"
        " CAST(julianday(:as_of) - julianday(opened_date) AS INTEGER) AS age_days"
        " FROM rework_orders WHERE status IN ('open','in_progress')"
        " ORDER BY opened_date LIMIT :limit",
    ),
    R(
        "packed-by-order",
        "Packed carton pieces by order",
        "SELECT po.code AS po, COUNT(*) AS cartons, SUM(c.quantity) AS pieces,"
        " SUM(CAST(c.gross_weight_kg AS REAL)) AS gross_kg"
        " FROM cartons c JOIN purchase_orders po ON po.id = c.po_id"
        " WHERE c.status != 'held' GROUP BY po.code ORDER BY po.code LIMIT :limit",
    ),
    R(
        "shipment-schedule",
        "Booked and moving shipments",
        "SELECT s.code AS shipment, po.code AS po, s.ship_date, s.method,"
        " s.quantity, s.status FROM shipments s"
        " JOIN purchase_orders po ON po.id = s.po_id"
        " WHERE s.status IN ('booked','loaded','in_transit')"
        " ORDER BY s.ship_date LIMIT :limit",
    ),
    R(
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
    R(
        "certificates-expiring",
        "Certificates expiring within 90 days of as-of",
        "SELECT code, kind, issuer, expiry_date, status,"
        " CAST(julianday(expiry_date) - julianday(:as_of) AS INTEGER) AS days_left"
        " FROM certificates WHERE status IN ('valid','expiring')"
        " AND julianday(expiry_date) - julianday(:as_of) <= 90"
        " ORDER BY expiry_date LIMIT :limit",
    ),
    R(
        "tna-overdue",
        "Pending TNA tasks past planned date",
        "SELECT po.code AS po, t.name AS task, t.owner, t.planned_date, t.status,"
        " CAST(julianday(:as_of) - julianday(t.planned_date) AS INTEGER) AS days_overdue"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE t.status IN ('pending','blocked') AND t.planned_date < :as_of"
        " ORDER BY t.planned_date LIMIT :limit",
    ),
    R(
        "audit-findings-open",
        "Open compliance findings by severity",
        "SELECT severity, category, COUNT(*) AS findings FROM audit_findings"
        " WHERE status != 'closed' GROUP BY severity, category"
        " ORDER BY severity, category",
    ),
    R(
        "style-smv",
        "Styles by SMV with operation count",
        "SELECT st.code AS style, st.category, st.smv_minutes,"
        " COUNT(op.id) AS operations FROM styles st"
        " LEFT JOIN operations op ON op.style_id = st.id"
        " GROUP BY st.code, st.category, st.smv_minutes"
        " ORDER BY CAST(st.smv_minutes AS REAL) DESC LIMIT :limit",
    ),
    R(
        "audit-activity",
        "Audit rows by actor and action (all time)",
        "SELECT actor, action, COUNT(*) AS events FROM audit_log"
        " GROUP BY actor, action ORDER BY events DESC LIMIT :limit",
    ),
    R(
        "bundle-shortages",
        "Bundles marked short by colour and size",
        "SELECT colour, size, COUNT(*) AS bundles, SUM(quantity) AS pieces"
        " FROM bundles WHERE status = 'short'"
        " GROUP BY colour, size ORDER BY pieces DESC LIMIT :limit",
    ),
    R(
        "fabric-test-failures",
        "Closed fabric tests that failed, by kind",
        "SELECT kind, COUNT(*) AS failures, COUNT(DISTINCT roll_id) AS rolls"
        " FROM fabric_tests WHERE status = 'closed' AND verdict = 'fail'"
        " GROUP BY kind ORDER BY failures DESC LIMIT :limit",
    ),
    R(
        "remnant-stock",
        "Available remnant metres by colour and shade lot",
        "SELECT colour, shade_lot, COUNT(*) AS pieces,"
        " SUM(CAST(metres AS REAL)) AS metres FROM remnants"
        " WHERE status = 'available' GROUP BY colour, shade_lot"
        " ORDER BY metres DESC LIMIT :limit",
    ),
    R(
        "finishing-progress",
        "Finished pieces by process across open orders",
        "SELECT process, SUM(quantity) AS done_pieces, SUM(defects) AS defects"
        " FROM finishing_entries WHERE status = 'done'"
        " GROUP BY process ORDER BY process LIMIT :limit",
    ),
    R(
        "lc-milestones-due",
        "Unpaid LC milestones by due date",
        "SELECT po.code AS po, lc.code AS milestone, lc.name, lc.amount_cents,"
        " lc.due_date, lc.status,"
        " CAST(julianday(lc.due_date) - julianday(:as_of) AS INTEGER) AS days_to_due"
        " FROM lc_milestones lc JOIN purchase_orders po ON po.id = lc.po_id"
        " WHERE lc.status != 'paid' ORDER BY lc.due_date LIMIT :limit",
    ),
    R(
        "capa-actions-overdue",
        "Overdue CAPA actions with finding severity",
        "SELECT f.code AS finding, f.severity, c.code AS action_code, c.owner,"
        " c.due_date, CAST(julianday(:as_of) - julianday(c.due_date) AS INTEGER)"
        " AS days_overdue FROM capa_actions c"
        " JOIN audit_findings f ON f.id = c.finding_id"
        " WHERE c.status NOT IN ('done', 'verified') AND c.due_date < :as_of"
        " ORDER BY days_overdue DESC LIMIT :limit",
    ),
    R(
        "cost-actuals-by-order",
        "Actual cost recorded per purchase order",
        "SELECT po.code AS po, SUM(ca.amount_cents) AS actual_cents,"
        " COUNT(*) AS entries FROM cost_actuals ca"
        " JOIN purchase_orders po ON po.id = ca.po_id"
        " GROUP BY po.code ORDER BY actual_cents DESC LIMIT :limit",
    ),
    R(
        "chemical-restrictions-active",
        "Active chemical restrictions on file",
        "SELECT code, substance, limit_value, unit, applies_to"
        " FROM chemical_restrictions WHERE status = 'active'"
        " ORDER BY substance LIMIT :limit",
    ),
    R(
        "grade-rules-by-style",
        "Grade rule coverage per style",
        "SELECT st.code AS style, COUNT(DISTINCT gr.measurement) AS measurements,"
        " COUNT(DISTINCT gr.size) AS sizes, COUNT(*) AS rules"
        " FROM grade_rules gr JOIN styles st ON st.id = gr.style_id"
        " GROUP BY st.code ORDER BY st.code LIMIT :limit",
    ),
    R(
        "shipment-packing",
        "Linked cartons and pieces per shipment",
        "SELECT s.code AS shipment, s.quantity AS declared,"
        " COUNT(sc.id) AS cartons, COALESCE(SUM(c.quantity), 0) AS linked_pieces"
        " FROM shipments s"
        " LEFT JOIN shipment_cartons sc ON sc.shipment_id = s.id"
        " LEFT JOIN cartons c ON c.id = sc.carton_id"
        " GROUP BY s.code, s.quantity ORDER BY s.code LIMIT :limit",
    ),
    R(
        "operator-efficiency",
        "Average operator efficiency by line and grade",
        "SELECT sl.code AS line, lo.skill_grade, COUNT(*) AS operators,"
        " CAST(AVG(lo.efficiency_bp) AS INTEGER) AS avg_efficiency_bp"
        " FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE lo.status = 'active' GROUP BY sl.code, lo.skill_grade"
        " ORDER BY sl.code, lo.skill_grade LIMIT :limit",
    ),
    R(
        "buyer-payment-behaviour",
        "Invoiced, paid and outstanding by buyer",
        "SELECT b.code AS buyer, SUM(i.amount_cents) AS invoiced_cents,"
        " SUM(i.paid_cents) AS paid_cents,"
        " SUM(i.amount_cents - i.paid_cents) AS outstanding_cents"
        " FROM buyers b JOIN invoices i ON i.buyer_id = b.id"
        " WHERE i.status != 'void' GROUP BY b.code"
        " ORDER BY outstanding_cents DESC LIMIT :limit",
    ),
    R(
        "cut-plan-efficiency",
        "Marker efficiency and planned quantity by cut plan",
        "SELECT cp.code AS cut_plan, po.code AS po, cp.efficiency_bp,"
        " cp.planned_qty, cp.plies, cp.status FROM cut_plans cp"
        " JOIN purchase_orders po ON po.id = cp.po_id"
        " ORDER BY cp.efficiency_bp DESC LIMIT :limit",
    ),
    R(
        "reservations-by-order",
        "Held and issued fabric metres per purchase order",
        "SELECT po.code AS po, r.status, COUNT(*) AS reservations,"
        " SUM(CAST(r.metres AS REAL)) AS metres FROM reservations r"
        " JOIN purchase_orders po ON po.id = r.po_id"
        " WHERE r.status IN ('held', 'issued')"
        " GROUP BY po.code, r.status ORDER BY po.code, r.status LIMIT :limit",
    ),
    R(
        "defects-by-category",
        "Recorded defects by category and severity",
        "SELECT category, severity, SUM(count) AS defects FROM defect_records"
        " GROUP BY category, severity ORDER BY defects DESC LIMIT :limit",
    ),
    R(
        "orders-by-buyer-status",
        "Orders, pieces and value by buyer and status",
        "SELECT b.code AS buyer, po.status, COUNT(*) AS orders,"
        " SUM(po.quantity) AS pieces,"
        " SUM(po.quantity * po.unit_price_cents) AS value_cents"
        " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
        " GROUP BY b.code, po.status ORDER BY b.code, po.status LIMIT :limit",
    ),
    R(
        "style-order-book",
        "Open orders and pieces by style with SMV",
        "SELECT s.code AS style, s.category, s.smv_minutes,"
        " COUNT(po.id) AS open_orders, SUM(po.quantity) AS pieces"
        " FROM styles s JOIN purchase_orders po ON po.style_id = s.id"
        " WHERE po.status IN ('confirmed','in_production')"
        " GROUP BY s.code, s.category, s.smv_minutes"
        " ORDER BY pieces DESC LIMIT :limit",
    ),
    R(
        "fabric-by-shade-lot",
        "Rolls and metres by fabric, colour and shade lot",
        "SELECT fabric_code, colour, shade_lot, status, COUNT(*) AS rolls,"
        " SUM(CAST(length_m AS REAL)) AS length_m FROM fabric_rolls"
        " GROUP BY fabric_code, colour, shade_lot, status"
        " ORDER BY fabric_code, colour, shade_lot LIMIT :limit",
    ),
    R(
        "roll-ageing",
        "Oldest rolls still awaiting inspection or issue",
        "SELECT code AS roll, fabric_code, colour, status, received_date,"
        " CAST(julianday(:as_of) - julianday(received_date) AS INTEGER) AS age_days,"
        " CAST(length_m AS REAL) AS length_m FROM fabric_rolls"
        " WHERE status IN ('received','inspected') AND received_date != ''"
        " ORDER BY age_days DESC, code LIMIT :limit",
    ),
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


def search_records(session: Session, term: str, *, limit: int = 50) -> dict[str, object]:
    """Find records by code or name across every coded entity.

    One set-based query per entity table with the search text bound and
    LIKE wildcards escaped, so a percent sign in the term matches
    literally. Results group by entity in declaration order.
    """
    term = v.require_text(term, "term", max_len=100)
    if not 1 <= limit <= 500:
        raise unusable("out_of_range", "limit must be between 1 and 500", field="limit")
    pattern = f"%{v.escape_like(term)}%"
    groups: list[dict[str, object]] = []
    total = 0
    for entity in ENTITIES:
        if not entity.has_code:
            continue
        columns = ["code"] + (["name"] if entity.field("name") else [])
        where = " OR ".join(f"{column} LIKE ? ESCAPE '\\'" for column in columns)
        rows = session.fetchall(
            f"SELECT code{', name' if 'name' in columns else ''} FROM {entity.table}"  # noqa: S608
            f" WHERE {where} ORDER BY code LIMIT ?",
            [*([pattern] * len(columns)), limit],
        )
        if rows:
            groups.append({"entity": entity.name, "matches": rows})
            total += len(rows)
    return {"term": term, "total": total, "groups": groups}
