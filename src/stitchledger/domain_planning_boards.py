"""Planning boards: TNA slack, amendments, certificates, certifications.

Critical-path tasks, buyer amendments and expiring credentials all
fail quietly until they block a shipment or an audit. These boards
surface them in the dated envelope with overdue and horizon counts
stated per owner, kind or skill.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import board
from stitchledger.errors import out_of_range
from stitchledger.store import Session


@board(
    "SELECT po.code AS po, po.ship_date,"
    " CAST(julianday(po.ship_date) - julianday(?) AS INTEGER) AS days_to_ship,"
    " COUNT(t.id) AS open_tasks,"
    " SUM(CASE WHEN t.planned_date < ? THEN 1 ELSE 0 END) AS overdue_tasks,"
    " SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
    " MIN(t.planned_date) AS earliest_open_planned,"
    " MAX(CAST(julianday(?) - julianday(t.planned_date) AS INTEGER)) AS max_days_overdue"
    " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id"
    " WHERE t.status IN ('pending', 'blocked')"
    " AND po.status IN ('confirmed', 'in_production')"
    " GROUP BY po.code, po.ship_date"
    " ORDER BY overdue_tasks DESC, po.ship_date, po.code",
    "po; ship_date; days_to_ship; open_tasks; overdue_tasks; blocked_tasks;"
    " earliest_open_planned; max_days_overdue;"
    " state='blocked_present' if blocked_tasks"
    " else 'overdue_present' if overdue_tasks else 'on_plan'",
    "'tna_at_risk' if total('blocked_tasks') or total('overdue_tasks')"
    " else 'tna_on_plan'",
    "orders=len(entries); overdue_tasks=total('overdue_tasks');"
    " blocked_tasks=total('blocked_tasks')",
    params=("as_of", "as_of", "as_of"),
)
def tna_slack_board(session: Session, *, as_of: date) -> None:
    """Open TNA tasks by order with overdue and blocked counts.

    An order's critical path is only as healthy as its most overdue
    open task; grouping by order with days to ship beside overdue
    count separates recoverable slippage from orders already lost.
    Blocked tasks count separately because they need a decision,
    not more time.
    """


@board(
    "SELECT kind, COUNT(*) AS proposed,"
    " COUNT(DISTINCT po_id) AS orders,"
    " MIN(substr(created_at, 1, 10)) AS oldest_proposed,"
    " MAX(CAST(julianday(?) - julianday(substr(created_at, 1, 10)) AS INTEGER))"
    "   AS max_age_days,"
    " SUM(CASE WHEN julianday(?) - julianday(substr(created_at, 1, 10)) > 14"
    "     THEN 1 ELSE 0 END) AS aged_over_fortnight"
    " FROM order_amendments WHERE status = 'proposed'"
    " GROUP BY kind ORDER BY aged_over_fortnight DESC, kind",
    "kind; proposed; orders; oldest_proposed; max_age_days; aged_over_fortnight",
    "'amendments_stale' if total('aged_over_fortnight') else 'amendments_current'",
    "amendment_kinds=len(entries); proposed=total('proposed');"
    " aged_over_fortnight=total('aged_over_fortnight')",
    params=("as_of", "as_of"),
)
def amendment_ageing_board(session: Session, *, as_of: date) -> None:
    """Proposed order amendments ageing by kind before buyer decision.

    A proposed quantity, price or ship-date change freezes planning
    for that order until decided; age from creation shows which
    amendments merchandising must chase. Applied and rejected
    amendments are history and stay out of the board.
    """


@board(
    "SELECT kind, COUNT(*) AS certificates,"
    " SUM(CASE WHEN expiry_date < ? THEN 1 ELSE 0 END) AS already_expired,"
    " SUM(CASE WHEN expiry_date >= ? AND expiry_date <= date(?, ?) THEN 1 ELSE 0 END)"
    "   AS expiring_in_horizon,"
    " MIN(expiry_date) AS earliest_expiry,"
    " COUNT(DISTINCT issuer) AS issuers"
    " FROM certificates WHERE status IN ('valid', 'expiring')"
    " GROUP BY kind ORDER BY already_expired DESC, earliest_expiry, kind",
    "kind; certificates; already_expired; expiring_in_horizon;"
    " earliest_expiry; issuers",
    "'certificates_expired' if total('already_expired')"
    " else 'certificates_expiring' if total('expiring_in_horizon')"
    " else 'certificates_current'",
    "horizon_days=horizon_days; certificate_kinds=len(entries);"
    " already_expired=total('already_expired');"
    " expiring_in_horizon=total('expiring_in_horizon')",
    params=("as_of", "as_of", "as_of", "horizon_modifier"),
)
def certificate_horizon_board(
    session: Session, *, as_of: date, horizon_days: int = 90
) -> dict[str, object]:
    """Certificates expiring inside the horizon, grouped by kind.

    Social, organic and chemical certificates gate buyer orders;
    renewal lead time means a certificate expiring inside ninety
    days is already work. Expired-but-still-valid-status rows are
    counted separately as the audit finding they would become.
    """
    if not 1 <= horizon_days <= 730:
        raise out_of_range("horizon_days must be between 1 and 730", field="horizon_days")
    return {"horizon_modifier": f"+{horizon_days} days"}


@board(
    "SELECT skill, COUNT(*) AS certifications,"
    " COUNT(DISTINCT operator_code) AS operators,"
    " SUM(CASE WHEN status = 'active' AND expiry_date >= ? THEN 1 ELSE 0 END)"
    "   AS active_valid,"
    " SUM(CASE WHEN status = 'active' AND expiry_date >= ?"
    "     AND expiry_date <= date(?, ?) THEN 1 ELSE 0 END) AS expiring_in_horizon,"
    " SUM(CASE WHEN status = 'active' AND expiry_date < ? THEN 1 ELSE 0 END)"
    "   AS lapsed_active,"
    " SUM(CASE WHEN level = 'advanced' AND status = 'active'"
    "     AND expiry_date >= ? THEN 1 ELSE 0 END) AS advanced_valid,"
    " MIN(CASE WHEN status = 'active' THEN expiry_date END) AS earliest_expiry"
    " FROM operator_certifications WHERE status != 'revoked'"
    " GROUP BY skill ORDER BY expiring_in_horizon DESC, skill",
    "skill; certifications; operators; active_valid; expiring_in_horizon;"
    " lapsed_active; advanced_valid; earliest_expiry;"
    " state='cliff_risk' if active_valid and expiring_in_horizon >= active_valid"
    " else 'renewal_due' if expiring_in_horizon else 'covered'",
    "'certification_cliff' if n_state('cliff_risk') else 'certification_covered'",
    "horizon_days=horizon_days; skills=len(entries);"
    " cliff_skills=n_state('cliff_risk')",
    params=("as_of", "as_of", "as_of", "horizon_modifier", "as_of", "as_of"),
)
def certification_gap_board(
    session: Session, *, as_of: date, horizon_days: int = 60
) -> dict[str, object]:
    """Operator certifications by skill with expiry exposure.

    A skill with two certified operators and both expiring inside
    the horizon is a staffing cliff, however healthy today's roster
    looks. Active, expired and expiring counts sit side by side so
    training plans target the skill, not the individual.
    """
    if not 1 <= horizon_days <= 730:
        raise out_of_range("horizon_days must be between 1 and 730", field="horizon_days")
    return {"horizon_modifier": f"+{horizon_days} days"}
