"""Planning boards: TNA slack, amendments, certificates, certifications.

Critical-path tasks, buyer amendments and expiring credentials all
fail quietly until they block a shipment or an audit. These boards
surface them in the dated envelope with overdue and horizon counts
stated per owner, kind or skill.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload, dated_payload
from stitchledger.store import Session, row_int


def tna_slack_board(session: Session, *, as_of: date) -> Payload:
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
    return dated_payload(
        as_of,
        orders=len(slack_entries),
        overdue_tasks=overdue_total,
        blocked_tasks=blocked_total,
        rows=slack_entries,
        verdict="tna_at_risk" if blocked_total or overdue_total else "tna_on_plan",
    )


def amendment_ageing_board(session: Session, *, as_of: date) -> Payload:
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
    return dated_payload(
        as_of,
        amendment_kinds=len(amendment_entries),
        proposed=sum(int(str(entry["proposed"])) for entry in amendment_entries),
        aged_over_fortnight=aged_total,
        rows=amendment_entries,
        verdict="amendments_stale" if aged_total else "amendments_current",
    )


def certificate_horizon_board(session: Session, *, as_of: date, horizon_days: int = 90) -> Payload:
    """Certificates expiring inside the horizon, grouped by kind.

    Social, organic and chemical certificates gate buyer orders;
    renewal lead time means a certificate expiring inside ninety
    days is already work. Expired-but-still-valid-status rows are
    counted separately as the audit finding they would become.
    """
    if not 1 <= horizon_days <= 730:
        raise unusable(
            "out_of_range", "horizon_days must be between 1 and 730", field="horizon_days"
        )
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
    return dated_payload(
        as_of,
        horizon_days=horizon_days,
        certificate_kinds=len(certificate_entries),
        already_expired=expired_total,
        expiring_in_horizon=expiring_total,
        rows=certificate_entries,
        verdict="certificates_expired"
        if expired_total
        else "certificates_expiring"
        if expiring_total
        else "certificates_current",
    )


def certification_gap_board(session: Session, *, as_of: date, horizon_days: int = 60) -> Payload:
    """Operator certifications by skill with expiry exposure.

    A skill with two certified operators and both expiring inside
    the horizon is a staffing cliff, however healthy today's roster
    looks. Active, expired and expiring counts sit side by side so
    training plans target the skill, not the individual.
    """
    if not 1 <= horizon_days <= 730:
        raise unusable(
            "out_of_range", "horizon_days must be between 1 and 730", field="horizon_days"
        )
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
    return dated_payload(
        as_of,
        horizon_days=horizon_days,
        skills=len(gap_entries),
        cliff_skills=cliff_skills,
        rows=gap_entries,
        verdict="certification_cliff" if cliff_skills else "certification_covered",
    )


def wash_batch_board(session: Session, *, as_of: date, days: int = 90) -> Payload:
    """Wash batch outcomes and shrinkage against recipe target.

    Shrinkage drifting from target changes garment measurements
    after cutting, so average actual shrinkage sits beside the
    recipe target per process. Failed batches count separately
    from done because rewash consumes the same machines twice.
    """
    if not 7 <= days <= 365:
        raise unusable("out_of_range", "days must be between 7 and 365", field="days")
    wash_rows = session.fetchall(
        "SELECT r.process, COUNT(b.id) AS batches,"
        " SUM(CASE WHEN b.status = 'done' THEN 1 ELSE 0 END) AS done_batches,"
        " SUM(CASE WHEN b.status = 'failed' THEN 1 ELSE 0 END) AS failed_batches,"
        " SUM(b.quantity) AS pieces,"
        " ROUND(AVG(CASE WHEN b.status = 'done' THEN b.shrinkage_bp END), 2)"
        "   AS avg_shrinkage_bp,"
        " ROUND(AVG(r.target_shrinkage_bp), 2) AS avg_target_bp,"
        " ROUND(SUM(CAST(b.garment_weight_kg AS REAL)), 2) AS garment_weight_kg"
        " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"
        " WHERE b.completed_date != '' AND b.completed_date > date(?, ?)"
        " AND b.completed_date <= ?"
        " GROUP BY r.process ORDER BY failed_batches DESC, r.process",
        (as_of.isoformat(), f"-{days} days", as_of.isoformat()),
    )
    wash_entries: list[Payload] = []
    for wash_row in wash_rows:
        done_batches = row_int(wash_row, "done_batches")
        failed_batches = row_int(wash_row, "failed_batches")
        wash_entries.append(
            {
                "process": wash_row["process"],
                "batches": row_int(wash_row, "batches"),
                "done_batches": done_batches,
                "failed_batches": failed_batches,
                "pieces": row_int(wash_row, "pieces"),
                "avg_shrinkage_bp": wash_row["avg_shrinkage_bp"],
                "avg_target_bp": wash_row["avg_target_bp"],
                "garment_weight_kg": wash_row["garment_weight_kg"],
                "state": "failures_present" if failed_batches else "washing_clean",
            }
        )
    failed_total = sum(int(str(entry["failed_batches"])) for entry in wash_entries)
    return dated_payload(
        as_of,
        days=days,
        processes=len(wash_entries),
        failed_batches=failed_total,
        rows=wash_entries,
        verdict="wash_failures" if failed_total else "wash_clean",
    )


def label_batch_board(session: Session, *, as_of: date) -> Payload:
    """Label batches by kind and status with void share.

    Carton and piece labels are controlled stationery: void batches
    signal misprints or mix-ups that can mislabel a shipment. Open
    issued-but-unprinted batches age against packing dates, so the
    oldest open batch per kind is named.
    """
    label_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS batches, SUM(label_count) AS labels,"
        " SUM(CASE WHEN status = 'issued' THEN 1 ELSE 0 END) AS issued_batches,"
        " SUM(CASE WHEN status = 'printed' THEN 1 ELSE 0 END) AS printed_batches,"
        " SUM(CASE WHEN status = 'applied' THEN 1 ELSE 0 END) AS applied_batches,"
        " SUM(CASE WHEN status = 'void' THEN 1 ELSE 0 END) AS void_batches,"
        " SUM(CASE WHEN status = 'void' THEN label_count ELSE 0 END) AS void_labels,"
        " MIN(CASE WHEN status = 'issued' THEN substr(created_at, 1, 10) END)"
        "   AS oldest_issued"
        " FROM label_batches GROUP BY kind ORDER BY void_batches DESC, kind",
        (),
    )
    label_entries: list[Payload] = []
    for label_row in label_rows:
        batch_count = row_int(label_row, "batches")
        void_batches = row_int(label_row, "void_batches")
        label_entries.append(
            {
                "kind": label_row["kind"],
                "batches": batch_count,
                "labels": row_int(label_row, "labels"),
                "issued_batches": row_int(label_row, "issued_batches"),
                "printed_batches": row_int(label_row, "printed_batches"),
                "applied_batches": row_int(label_row, "applied_batches"),
                "void_batches": void_batches,
                "void_labels": row_int(label_row, "void_labels"),
                "void_share_pct": v.percent_text(void_batches, batch_count),
                "oldest_issued": label_row["oldest_issued"],
            }
        )
    void_total = sum(int(str(entry["void_batches"])) for entry in label_entries)
    return dated_payload(
        as_of,
        label_kinds=len(label_entries),
        void_batches=void_total,
        rows=label_entries,
        verdict="label_voids_present" if void_total else "labels_clean",
    )


def incentive_payout_board(session: Session, *, as_of: date) -> Payload:
    """Incentive payouts by period and scheme with zero-payout count.

    A scheme paying nobody is either miscalibrated or the line
    missed its gate; zero payouts beside average efficiency tells
    which. Amounts group by period so payroll sees the latest
    period first.
    """
    payout_rows = session.fetchall(
        "SELECT p.period, s.name AS scheme, COUNT(*) AS payouts,"
        " COUNT(DISTINCT p.operator_code) AS operators,"
        " SUM(p.pieces) AS pieces, SUM(p.amount_cents) AS amount_cents,"
        " SUM(CASE WHEN p.amount_cents = 0 THEN 1 ELSE 0 END) AS zero_payouts,"
        " ROUND(AVG(p.efficiency_bp) / 100.0, 2) AS avg_efficiency_pct,"
        " SUM(CASE WHEN p.status = 'paid' THEN p.amount_cents ELSE 0 END) AS paid_cents"
        " FROM incentive_payouts p JOIN incentive_schemes s ON s.id = p.scheme_id"
        " GROUP BY p.period, s.name ORDER BY p.period DESC, s.name",
        (),
    )
    payout_entries: list[Payload] = []
    for payout_row in payout_rows:
        payout_count = row_int(payout_row, "payouts")
        zero_payouts = row_int(payout_row, "zero_payouts")
        payout_entries.append(
            {
                "period": payout_row["period"],
                "scheme": payout_row["scheme"],
                "payouts": payout_count,
                "operators": row_int(payout_row, "operators"),
                "pieces": row_int(payout_row, "pieces"),
                "amount_cents": row_int(payout_row, "amount_cents"),
                "paid_cents": row_int(payout_row, "paid_cents"),
                "zero_payouts": zero_payouts,
                "zero_share_pct": v.percent_text(zero_payouts, payout_count),
                "avg_efficiency_pct": payout_row["avg_efficiency_pct"],
            }
        )
    zero_total = sum(int(str(entry["zero_payouts"])) for entry in payout_entries)
    return dated_payload(
        as_of,
        period_schemes=len(payout_entries),
        zero_payouts=zero_total,
        rows=payout_entries,
        verdict="incentive_zeroes_present" if zero_total else "incentive_paying",
    )


def fit_comment_board(session: Session, *, as_of: date) -> Payload:
    """Open fit comments by area and severity with oldest age.

    A critical fit comment open past sample approval becomes a
    bulk defect; grouping by garment area shows whether pattern,
    measurement or workmanship owns the backlog. Verified comments
    are history and stay out.
    """
    comment_rows = session.fetchall(
        "SELECT area, severity, COUNT(*) AS comments,"
        " COUNT(DISTINCT sample_id) AS samples,"
        " SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_comments,"
        " SUM(CASE WHEN status = 'addressed' THEN 1 ELSE 0 END) AS addressed_comments,"
        " MIN(substr(created_at, 1, 10)) AS oldest_created,"
        " MAX(CAST(julianday(?) - julianday(substr(created_at, 1, 10)) AS INTEGER))"
        "   AS max_age_days"
        " FROM fit_comments WHERE status IN ('open', 'addressed')"
        " GROUP BY area, severity"
        " ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 ELSE 2 END,"
        " open_comments DESC, area",
        (as_of.isoformat(),),
    )
    comment_entries: list[Payload] = []
    for comment_row in comment_rows:
        comment_entries.append(
            {
                "area": comment_row["area"],
                "severity": comment_row["severity"],
                "comments": row_int(comment_row, "comments"),
                "samples": row_int(comment_row, "samples"),
                "open_comments": row_int(comment_row, "open_comments"),
                "addressed_comments": row_int(comment_row, "addressed_comments"),
                "oldest_created": comment_row["oldest_created"],
                "max_age_days": row_int(comment_row, "max_age_days"),
            }
        )
    critical_open = sum(
        int(str(entry["open_comments"]))
        for entry in comment_entries
        if entry["severity"] == "critical"
    )
    return dated_payload(
        as_of,
        area_severities=len(comment_entries),
        critical_open=critical_open,
        rows=comment_entries,
        verdict="fit_critical_open" if critical_open else "fit_comments_managed",
    )
