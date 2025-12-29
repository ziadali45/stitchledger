"""Quality analytics: defect trend and inspector calibration.

Pareto and first-pass boards state where defects are. These boards
state where they are heading: category counts in the current window
against the prior window of equal length, and whether one
inspector's accept rate and defect density drift from the pooled
rate.
"""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.store import Session


def _window(as_of: date, window_days: int) -> tuple[date, date]:
    days = v.require_range(v.parse_int(window_days, "window_days"), "window_days", 1, 730)
    return as_of - timedelta(days=days), as_of - timedelta(days=2 * days)


@board(
    "SELECT d.category,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
    "   AS current_defects,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count ELSE 0 END)"
    "   AS prior_defects,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ? THEN d.count *"
    "   CASE d.severity WHEN 'critical' THEN 5 WHEN 'major' THEN 2 ELSE 1 END"
    "   ELSE 0 END) AS weighted_current,"
    " SUM(CASE WHEN defect_day > ? AND defect_day <= ?"
    "   AND d.severity = 'critical' THEN d.count ELSE 0 END)"
    "   AS critical_current"
    " FROM (SELECT *, COALESCE(i.inspected_date,"
    "     substr(i.created_at, 1, 10)) AS defect_day"
    "   FROM defect_records d"
    "   JOIN inspections i ON i.id = d.inspection_id) d"
    " WHERE defect_day > ? AND defect_day <= ?"
    " GROUP BY d.category ORDER BY current_defects DESC, d.category",
    "category; current_defects; prior_defects;"
    " change=current_defects - prior_defects;"
    " _change_pct=q(change * 100 / prior_defects) if prior_defects else None;"
    " change_pct=str(_change_pct) if _change_pct is not None else None;"
    " share_pct=pct_text(current_defects, total_current_defects);"
    " weighted_current; critical_current;"
    " state='rising' if current_defects >= 20"
    "   and (not prior_defects or _change_pct >= 25)"
    "   else 'cleared' if not current_defects and prior_defects"
    "   else 'falling' if prior_defects and _change_pct <= -25"
    "   else 'new' if not prior_defects and current_defects"
    "   else 'stable'",
    "'rising_defects' if n_state('rising')"
    " else 'no_defects'"
    "   if not total('current_defects') and not total('prior_defects')"
    " else 'improving'"
    "   if total('prior_defects')"
    "   and total('current_defects') * 4 <= total('prior_defects') * 3"
    " else 'stable'",
    "window_days=window_days;"
    " current_window=[current_start, as_of_text];"
    " prior_window=[prior_start, current_start];"
    " total_current=total('current_defects');"
    " total_prior=total('prior_defects');"
    " rising_categories=names_where('state', 'rising', 'category')",
    params=(
        "current_start",
        "as_of",
        "prior_start",
        "current_start",
        "current_start",
        "as_of",
        "current_start",
        "as_of",
        "prior_start",
        "as_of",
    ),
)
def defect_trend_board(
    session: Session, *, as_of: date, window_days: int = 90
) -> dict[str, str]:
    """Defect counts by category, current window against the prior one.

    A category is rising only with at least twenty current defects
    and a twenty-five percent increase, so small-count noise does not
    trigger a corrective-action meeting. Severity weighting uses the
    same critical/major/minor weights as defect costing.
    """
    current_start, prior_start = _window(as_of, window_days)
    return {
        "current_start": current_start.isoformat(),
        "prior_start": prior_start.isoformat(),
    }


@board(
    "SELECT COALESCE(NULLIF(inspector, ''), 'unrecorded') AS inspector,"
    " COUNT(*) AS lots,"
    " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
    " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
    " COALESCE(SUM(sample_size), 0) AS sampled,"
    " COALESCE(SUM(defects_found), 0) AS defects"
    " FROM inspections WHERE status = 'closed'"
    " AND inspected_date IS NOT NULL"
    " AND inspected_date > ? AND inspected_date <= ?"
    " GROUP BY inspector ORDER BY lots DESC, inspector",
    "inspector; lots; accepted; rejected;"
    " _accept_rate=accepted * 100 / lots if lots else dec(0);"
    " accept_rate_pct=str(q(_accept_rate)); sampled; defects;"
    " _dph=defects * 100 / sampled if sampled else dec(0);"
    " defects_per_hundred=str(q(_dph));"
    " _pooled=total_defects * 100 / total_sampled if total_sampled else dec(0);"
    " _ratio=_dph / _pooled if _pooled else dec(0);"
    " density_ratio=str(q(_ratio));"
    " state='insufficient_data' if lots < minimum"
    "   else 'lenient_suspect'"
    "     if _accept_rate >= 90 and _pooled and _ratio <= dec('0.5')"
    "   else 'harsh_suspect'"
    "     if _accept_rate <= 60 and _pooled and _ratio >= dec('1.5')"
    "   else 'calibrated'",
    "'calibration_review'"
    " if n_state('lenient_suspect') + n_state('harsh_suspect')"
    " else 'calibrated' if total('lots') else 'no_closed_inspections'",
    "window_days=window_days; min_lots=minimum; lots=total('lots');"
    " sampled=total('sampled'); defects=total('defects');"
    " pooled_defects_per_hundred=str(q(total('defects') * 100"
    "   / total('sampled'))) if total('sampled') else '0.00';"
    " suspects=[entry['inspector'] for entry in entries"
    "   if entry['state'] in ('lenient_suspect', 'harsh_suspect')]",
    params=("current_start", "as_of"),
)
def inspector_calibration_board(
    session: Session, *, as_of: date, window_days: int = 90, min_lots: int = 3
) -> dict[str, object]:
    """Inspector accept rate and defect density against the pooled rate.

    An inspector is flagged only with enough closed lots to judge:
    lenient when almost everything passes while recorded defect
    density runs at half the pooled rate or less, harsh when most
    lots fail at one-and-a-half times the pooled density. The flag
    is a calibration review prompt, not a verdict on the person.
    """
    current_start, _prior_start = _window(as_of, window_days)
    return {
        "current_start": current_start.isoformat(),
        "minimum": v.require_range(
            v.parse_int(min_lots, "min_lots"), "min_lots", 1, 100
        ),
    }
