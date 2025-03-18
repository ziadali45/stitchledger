"""Planning boards: TNA slack, amendments, certificates, certifications.

Critical-path tasks, buyer amendments and expiring credentials all
fail quietly until they block a shipment or an audit. These boards
surface them in the dated envelope with overdue and horizon counts
stated per owner, kind or skill.
"""

from __future__ import annotations

from datetime import date

from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def tna_slack_board(session: Session, *, as_of: date) -> BoardResult:
    """Open TNA tasks by order with overdue and blocked counts.

    An order's critical path is only as healthy as its most overdue
    open task; grouping by order with days to ship beside overdue
    count separates recoverable slippage from orders already lost.
    Blocked tasks count separately because they need a decision,
    not more time.
    """
    slack_rows = session.fetchall(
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
        (as_of.isoformat(), as_of.isoformat(), as_of.isoformat()),
    )
    slack_entries: list[Payload] = []
    for slack_row in slack_rows:
        overdue_tasks = row_int(slack_row, "overdue_tasks")
        blocked_tasks = row_int(slack_row, "blocked_tasks")
        slack_entries.append(
            {
                "po": slack_row["po"],
                "ship_date": slack_row["ship_date"],
                "days_to_ship": row_int(slack_row, "days_to_ship"),
                "open_tasks": row_int(slack_row, "open_tasks"),
                "overdue_tasks": overdue_tasks,
                "blocked_tasks": blocked_tasks,
                "earliest_open_planned": slack_row["earliest_open_planned"],
                "max_days_overdue": row_int(slack_row, "max_days_overdue"),
                "state": "blocked_present"
                if blocked_tasks
                else "overdue_present"
                if overdue_tasks
                else "on_plan",
            }
        )
    blocked_total = sum(int(str(entry["blocked_tasks"])) for entry in slack_entries)
    overdue_total = sum(int(str(entry["overdue_tasks"])) for entry in slack_entries)
    return (
        as_of,
        slack_entries,
        ("tna_at_risk" if blocked_total or overdue_total else "tna_on_plan"),
        {
            "orders": len(slack_entries),
            "overdue_tasks": overdue_total,
            "blocked_tasks": blocked_total,
        },
    )


def amendment_ageing_board(session: Session, *, as_of: date) -> BoardResult:
    """Proposed order amendments ageing by kind before buyer decision.

    A proposed quantity, price or ship-date change freezes planning
    for that order until decided; age from creation shows which
    amendments merchandising must chase. Applied and rejected
    amendments are history and stay out of the board.
    """
    amendment_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS proposed,"
        " COUNT(DISTINCT po_id) AS orders,"
        " MIN(substr(created_at, 1, 10)) AS oldest_proposed,"
        " MAX(CAST(julianday(?) - julianday(substr(created_at, 1, 10)) AS INTEGER))"
        "   AS max_age_days,"
        " SUM(CASE WHEN julianday(?) - julianday(substr(created_at, 1, 10)) > 14"
        "     THEN 1 ELSE 0 END) AS aged_over_fortnight"
        " FROM order_amendments WHERE status = 'proposed'"
        " GROUP BY kind ORDER BY aged_over_fortnight DESC, kind",
        (as_of.isoformat(), as_of.isoformat()),
    )
    amendment_entries: list[Payload] = []
    for amendment_row in amendment_rows:
        amendment_entries.append(
            {
                "kind": amendment_row["kind"],
                "proposed": row_int(amendment_row, "proposed"),
                "orders": row_int(amendment_row, "orders"),
                "oldest_proposed": amendment_row["oldest_proposed"],
                "max_age_days": row_int(amendment_row, "max_age_days"),
                "aged_over_fortnight": row_int(amendment_row, "aged_over_fortnight"),
            }
        )
    aged_total = sum(int(str(entry["aged_over_fortnight"])) for entry in amendment_entries)
    return (
        as_of,
        amendment_entries,
        ("amendments_stale" if aged_total else "amendments_current"),
        {
            "amendment_kinds": len(amendment_entries),
            "proposed": sum(int(str(entry["proposed"])) for entry in amendment_entries),
            "aged_over_fortnight": aged_total,
        },
    )


def certificate_horizon_board(
    session: Session, *, as_of: date, horizon_days: int = 90
) -> BoardResult:
    """Certificates expiring inside the horizon, grouped by kind.

    Social, organic and chemical certificates gate buyer orders;
    renewal lead time means a certificate expiring inside ninety
    days is already work. Expired-but-still-valid-status rows are
    counted separately as the audit finding they would become.
    """
    if not 1 <= horizon_days <= 730:
        raise out_of_range("horizon_days must be between 1 and 730", field="horizon_days")
    certificate_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS certificates,"
        " SUM(CASE WHEN expiry_date < ? THEN 1 ELSE 0 END) AS already_expired,"
        " SUM(CASE WHEN expiry_date >= ? AND expiry_date <= date(?, ?) THEN 1 ELSE 0 END)"
        "   AS expiring_in_horizon,"
        " MIN(expiry_date) AS earliest_expiry,"
        " COUNT(DISTINCT issuer) AS issuers"
        " FROM certificates WHERE status IN ('valid', 'expiring')"
        " GROUP BY kind ORDER BY already_expired DESC, earliest_expiry, kind",
        (as_of.isoformat(), as_of.isoformat(), as_of.isoformat(), f"+{horizon_days} days"),
    )
    certificate_entries: list[Payload] = []
    for certificate_row in certificate_rows:
        certificate_entries.append(
            {
                "kind": certificate_row["kind"],
                "certificates": row_int(certificate_row, "certificates"),
                "already_expired": row_int(certificate_row, "already_expired"),
                "expiring_in_horizon": row_int(certificate_row, "expiring_in_horizon"),
                "earliest_expiry": certificate_row["earliest_expiry"],
                "issuers": row_int(certificate_row, "issuers"),
            }
        )
    expired_total = sum(int(str(entry["already_expired"])) for entry in certificate_entries)
    expiring_total = sum(int(str(entry["expiring_in_horizon"])) for entry in certificate_entries)
    return (
        as_of,
        certificate_entries,
        (
            "certificates_expired"
            if expired_total
            else "certificates_expiring"
            if expiring_total
            else "certificates_current"
        ),
        {
            "horizon_days": horizon_days,
            "certificate_kinds": len(certificate_entries),
            "already_expired": expired_total,
            "expiring_in_horizon": expiring_total,
        },
    )


def certification_gap_board(
    session: Session, *, as_of: date, horizon_days: int = 60
) -> BoardResult:
    """Operator certifications by skill with expiry exposure.

    A skill with two certified operators and both expiring inside
    the horizon is a staffing cliff, however healthy today's roster
    looks. Active, expired and expiring counts sit side by side so
    training plans target the skill, not the individual.
    """
    if not 1 <= horizon_days <= 730:
        raise out_of_range("horizon_days must be between 1 and 730", field="horizon_days")
    gap_rows = session.fetchall(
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
        (
            as_of.isoformat(),
            as_of.isoformat(),
            as_of.isoformat(),
            f"+{horizon_days} days",
            as_of.isoformat(),
            as_of.isoformat(),
        ),
    )
    gap_entries: list[Payload] = []
    for gap_row in gap_rows:
        active_valid = row_int(gap_row, "active_valid")
        expiring = row_int(gap_row, "expiring_in_horizon")
        gap_entries.append(
            {
                "skill": gap_row["skill"],
                "certifications": row_int(gap_row, "certifications"),
                "operators": row_int(gap_row, "operators"),
                "active_valid": active_valid,
                "expiring_in_horizon": expiring,
                "lapsed_active": row_int(gap_row, "lapsed_active"),
                "advanced_valid": row_int(gap_row, "advanced_valid"),
                "earliest_expiry": gap_row["earliest_expiry"],
                "state": "cliff_risk"
                if active_valid and expiring >= active_valid
                else "renewal_due"
                if expiring
                else "covered",
            }
        )
    cliff_skills = sum(1 for entry in gap_entries if entry["state"] == "cliff_risk")
    return (
        as_of,
        gap_entries,
        ("certification_cliff" if cliff_skills else "certification_covered"),
        {"horizon_days": horizon_days, "skills": len(gap_entries), "cliff_skills": cliff_skills},
    )
