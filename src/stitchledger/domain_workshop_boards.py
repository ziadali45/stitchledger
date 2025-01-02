"""Workshop boards: wash batches, labels, incentives, fit comments.

Finishing-adjacent work fails in its own ledgers: wash shrinkage
drifts, label batches void, incentive schemes pay nobody, fit
comments stay critical. These boards read those ledgers directly
in the dated envelope.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload, dated_payload
from stitchledger.store import Session, row_int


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
        " WHERE (b.completed_date != '' AND b.completed_date > date(?, ?)"
        " AND b.completed_date <= ?)"
        " OR (b.status = 'failed' AND substr(b.created_at, 1, 10) > date(?, ?)"
        " AND substr(b.created_at, 1, 10) <= ?)"
        " GROUP BY r.process ORDER BY failed_batches DESC, r.process",
        (
            as_of.isoformat(),
            f"-{days} days",
            as_of.isoformat(),
            as_of.isoformat(),
            f"-{days} days",
            as_of.isoformat(),
        ),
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
