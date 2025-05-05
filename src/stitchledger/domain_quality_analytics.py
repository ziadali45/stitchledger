"""Quality analytics: defect trend, inspector calibration, rework queue.

Pareto and first-pass boards state where defects are. These boards
state where they are heading: category counts in the current window
against the prior window of equal length, whether one inspector's
accept rate and defect density drift from the pooled rate, and what
the open rework queue costs to clear defect code by defect code at
stated rates and daily capacity.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def _window(as_of: date, window_days: int) -> tuple[date, date]:
    days = v.require_range(v.parse_int(window_days, "window_days"), "window_days", 1, 730)
    return as_of - timedelta(days=days), as_of - timedelta(days=2 * days)


def defect_trend_board(session: Session, *, as_of: date, window_days: int = 90) -> BoardResult:
    """Defect counts by category, current window against the prior one.

    A category is rising only with at least twenty current defects
    and a twenty-five percent increase, so small-count noise does not
    trigger a corrective-action meeting. Severity weighting uses the
    same critical/major/minor weights as defect costing.
    """
    current_start, prior_start = _window(as_of, window_days)
    defect_trend_rows = session.fetchall(
        "SELECT d.category,"
        " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
        "   AS current_defects,"
        " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
        "   AS prior_defects,"
        " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count *"
        "   CASE d.severity WHEN 'critical' THEN 5 WHEN 'major' THEN 2 ELSE 1 END"
        "   ELSE 0 END) AS weighted_current,"
        " SUM(CASE WHEN defect_day > ? AND defect_day <= ?"
        "   AND d.severity = 'critical' THEN d.count ELSE 0 END) AS critical_current"
        " FROM (SELECT *, COALESCE(i.inspected_date, substr(i.created_at, 1, 10))"
        "   AS defect_day FROM defect_records d"
        "   JOIN inspections i ON i.id = d.inspection_id) d"
        " WHERE defect_day > ? AND defect_day <= ?"
        " GROUP BY d.category ORDER BY current_defects DESC, d.category",
        (
            current_start.isoformat(),
            as_of.isoformat(),
            prior_start.isoformat(),
            current_start.isoformat(),
            current_start.isoformat(),
            as_of.isoformat(),
            current_start.isoformat(),
            as_of.isoformat(),
            prior_start.isoformat(),
            as_of.isoformat(),
        ),
    )
    total_current = sum(row_int(row, "current_defects") for row in defect_trend_rows)
    total_prior = sum(row_int(row, "prior_defects") for row in defect_trend_rows)
    defect_trend_entries: list[Payload] = []
    for row in defect_trend_rows:
        current = row_int(row, "current_defects")
        prior = row_int(row, "prior_defects")
        if prior:
            change_pct: Decimal | None = v.quantize(Decimal(current - prior) * 100 / prior)
        else:
            change_pct = None
        if current >= 20 and (prior == 0 or (change_pct is not None and change_pct >= 25)):
            defect_trend_state = "rising"
        elif current == 0 and prior:
            defect_trend_state = "cleared"
        elif prior and change_pct is not None and change_pct <= -25:
            defect_trend_state = "falling"
        elif prior == 0 and current:
            defect_trend_state = "new"
        else:
            defect_trend_state = "stable"
        defect_trend_entries.append(
            {
                "category": row["category"],
                "current_defects": current,
                "prior_defects": prior,
                "change": current - prior,
                "change_pct": str(change_pct) if change_pct is not None else None,
                "share_pct": v.percent_text(current, total_current),
                "weighted_current": row_int(row, "weighted_current"),
                "critical_current": row_int(row, "critical_current"),
                "state": defect_trend_state,
            }
        )
    if any(row["state"] == "rising" for row in defect_trend_entries):
        defect_trend_verdict = "rising_defects"
    elif total_current == 0 and total_prior == 0:
        defect_trend_verdict = "no_defects"
    elif total_prior and total_current * 4 <= total_prior * 3:
        defect_trend_verdict = "improving"
    else:
        defect_trend_verdict = "stable"
    return (
        as_of,
        defect_trend_entries,
        defect_trend_verdict,
        {
            "window_days": window_days,
            "current_window": [current_start.isoformat(), as_of.isoformat()],
            "prior_window": [prior_start.isoformat(), current_start.isoformat()],
            "total_current": total_current,
            "total_prior": total_prior,
            "rising_categories": [
                row["category"] for row in defect_trend_entries if row["state"] == "rising"
            ],
        },
    )


def inspector_calibration_board(
    session: Session, *, as_of: date, window_days: int = 90, min_lots: int = 3
) -> BoardResult:
    """Inspector accept rate and defect density against the pooled rate.

    An inspector is flagged only with enough closed lots to judge:
    lenient when almost everything passes while recorded defect
    density runs at half the pooled rate or less, harsh when most
    lots fail at one-and-a-half times the pooled density. The flag
    is a calibration review prompt, not a verdict on the person.
    """
    current_start, _prior_start = _window(as_of, window_days)
    minimum = v.require_range(v.parse_int(min_lots, "min_lots"), "min_lots", 1, 100)
    inspector_calibration_rows = session.fetchall(
        "SELECT COALESCE(NULLIF(inspector, ''), 'unrecorded') AS inspector,"
        " COUNT(*) AS lots,"
        " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
        " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
        " COALESCE(SUM(sample_size), 0) AS sampled,"
        " COALESCE(SUM(defects_found), 0) AS defects"
        " FROM inspections WHERE status = 'closed' AND inspected_date IS NOT NULL"
        " AND inspected_date > ? AND inspected_date <= ?"
        " GROUP BY inspector ORDER BY lots DESC, inspector",
        (current_start.isoformat(), as_of.isoformat()),
    )
    total_lots = sum(row_int(row, "lots") for row in inspector_calibration_rows)
    total_sampled = sum(row_int(row, "sampled") for row in inspector_calibration_rows)
    total_defects = sum(row_int(row, "defects") for row in inspector_calibration_rows)
    pooled_dph = Decimal(total_defects * 100) / total_sampled if total_sampled else Decimal(0)
    inspector_calibration_entries: list[Payload] = []
    for row in inspector_calibration_rows:
        inspector_calibration_lots = row_int(row, "lots")
        accepted = row_int(row, "accepted")
        sampled = row_int(row, "sampled")
        defects = row_int(row, "defects")
        accept_rate = (
            Decimal(accepted * 100) / inspector_calibration_lots
            if inspector_calibration_lots
            else Decimal(0)
        )
        dph = Decimal(defects * 100) / sampled if sampled else Decimal(0)
        ratio = dph / pooled_dph if pooled_dph else Decimal(0)
        if inspector_calibration_lots < minimum:
            inspector_calibration_state = "insufficient_data"
        elif accept_rate >= 90 and pooled_dph and ratio <= Decimal("0.5"):
            inspector_calibration_state = "lenient_suspect"
        elif accept_rate <= 60 and pooled_dph and ratio >= Decimal("1.5"):
            inspector_calibration_state = "harsh_suspect"
        else:
            inspector_calibration_state = "calibrated"
        inspector_calibration_entries.append(
            {
                "inspector": row["inspector"],
                "lots": inspector_calibration_lots,
                "accepted": accepted,
                "rejected": row_int(row, "rejected"),
                "accept_rate_pct": str(v.quantize(accept_rate)),
                "sampled": sampled,
                "defects": defects,
                "defects_per_hundred": str(v.quantize(dph)),
                "density_ratio": str(v.quantize(ratio)),
                "state": inspector_calibration_state,
            }
        )
    suspects = [
        row["inspector"]
        for row in inspector_calibration_entries
        if row["state"] in ("lenient_suspect", "harsh_suspect")
    ]
    if suspects:
        inspector_calibration_verdict = "calibration_review"
    elif total_lots:
        inspector_calibration_verdict = "calibrated"
    else:
        inspector_calibration_verdict = "no_closed_inspections"
    return (
        as_of,
        inspector_calibration_entries,
        inspector_calibration_verdict,
        {
            "window_days": window_days,
            "min_lots": minimum,
            "lots": total_lots,
            "sampled": total_sampled,
            "defects": total_defects,
            "pooled_defects_per_hundred": str(v.quantize(pooled_dph)),
            "suspects": suspects,
        },
    )
