"""Trend boards: line efficiency direction and defect drift.

Risk boards score the present order book; trend boards read the
recent past -- whether line efficiency is falling and whether the
defect rate is drifting by CUSUM -- so supervision acts on direction,
not only on today's snapshot."""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger.boards import board
from stitchledger.errors import out_of_range
from stitchledger.store import Session


@board(
    "WITH daily AS ("
    " SELECT sl.code AS line, entry_date,"
    "  SUM(produced) AS produced, SUM(defects) AS defects"
    " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
    " WHERE entry_date >= ? AND entry_date <= ?"
    " GROUP BY sl.code, entry_date)"
    " SELECT line,"
    " SUM(CASE WHEN entry_date >= ? THEN produced ELSE 0 END)"
    "   AS recent_produced,"
    " SUM(CASE WHEN entry_date < ? THEN produced ELSE 0 END)"
    "   AS prior_produced,"
    " SUM(CASE WHEN entry_date >= ? THEN defects ELSE 0 END)"
    "   AS recent_defects,"
    " SUM(CASE WHEN entry_date >= ? THEN 1 ELSE 0 END) AS recent_days,"
    " SUM(CASE WHEN entry_date >= ?"
    "   THEN CAST(julianday(entry_date) - julianday(?) AS INTEGER)"
    "   ELSE 0 END) AS sum_x,"
    " SUM(CASE WHEN entry_date >= ?"
    "   THEN CAST(julianday(entry_date) - julianday(?) AS INTEGER)"
    "     * produced ELSE 0 END) AS sum_xy,"
    " SUM(CASE WHEN entry_date >= ?"
    "   THEN CAST(julianday(entry_date) - julianday(?) AS INTEGER)"
    "     * CAST(julianday(entry_date) - julianday(?) AS INTEGER)"
    "   ELSE 0 END) AS sum_xx"
    " FROM daily GROUP BY line ORDER BY line",
    "line; recent_produced; prior_produced;"
    " recent_dhu=q(recent_defects * 100 / recent_produced)"
    "   if recent_produced else None;"
    " _denominator=recent_days * sum_xx - sum_x * sum_x;"
    " _slope=(recent_days * sum_xy - sum_x * recent_produced) / _denominator"
    "   if recent_days >= 2 and _denominator else 0;"
    " slope_pieces_per_day=q(_slope);"
    " state='falling' if _slope < 0 and prior_produced > 0"
    "     and recent_produced * 10 < prior_produced * 9"
    "   else 'rising' if _slope > 0 else 'flat'",
    "'line_falling' if n_state('falling') else 'lines_steady'",
    "window_days=window; lines=len(entries); falling=n_state('falling')",
    params=(
        "prior_start", "as_of",
        "recent_start", "recent_start", "recent_start", "recent_start",
        "recent_start", "recent_start", "recent_start", "recent_start",
        "recent_start", "recent_start", "recent_start",
    ),
)
def line_efficiency_trend(
    session: Session, *, as_of: date, window_days: int = 14
) -> dict[str, object]:
    """Sewing-line output trend: recent window against the one before.

    Daily produced totals per line feed a least-squares slope over
    the recent window (exact integer sums, one Decimal division),
    and defects per hundred units compare across windows. A line is
    falling when its slope is negative and recent output is under
    ninety percent of the prior window, so one quiet day alone
    never flags a line.
    """
    if not 3 <= window_days <= 60:
        raise out_of_range("window_days must be between 3 and 60", field="window_days")
    recent_start = as_of - timedelta(days=window_days - 1)
    return {
        "window": window_days,
        "recent_start": recent_start.isoformat(),
        "prior_start": (recent_start - timedelta(days=window_days)).isoformat(),
    }


@board(
    "WITH monthly AS ("
    " SELECT dr.defect_code, substr(i.inspected_date, 1, 7) AS month,"
    "  SUM(dr.count) AS defects"
    " FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id"
    " WHERE i.inspected_date >= ? AND i.inspected_date <= ?"
    " AND i.inspected_date != ''"
    " GROUP BY dr.defect_code, month),"
    " ranked AS ("
    " SELECT defect_code, month, defects,"
    "  ROW_NUMBER() OVER (PARTITION BY defect_code ORDER BY month) AS rn,"
    "  COUNT(*) OVER (PARTITION BY defect_code) AS months_seen"
    " FROM monthly)"
    " SELECT defect_code, months_seen, SUM(defects) AS total_defects,"
    "  MAX(months_seen / 2, 1) AS baseline_months,"
    "  SUM(CASE WHEN rn <= MAX(months_seen / 2, 1) THEN defects ELSE 0 END)"
    "    AS baseline_total,"
    "  MAX(month) AS latest_month,"
    "  SUM(CASE WHEN rn = months_seen THEN defects ELSE 0 END) AS latest_count,"
    "  group_concat(CASE WHEN rn > MAX(months_seen / 2, 1) THEN defects END, char(31))"
    "    AS later_text"
    " FROM (SELECT * FROM ranked ORDER BY defect_code, month)"
    " GROUP BY defect_code ORDER BY defect_code",
    "defect_code; months_seen; total_defects;"
    " _baseline=baseline_total / baseline_months;"
    " baseline_monthly_mean=q(_baseline);"
    " _later=[dec(part) for part in text_list(later_text)];"
    " _running=sum([count - _baseline for count in _later]);"
    " cusum_end=q(_running);"
    " cusum_peak=q(peak_deviation(_later, _baseline));"
    " latest_month; latest_count;"
    " state='drifting' if months_seen >= 3"
    "     and _running > 2 * _baseline and _baseline > 0"
    "   else 'stable'",
    "'defect_drift' if n_state('drifting') else 'defects_stable'",
    "months=months; defect_codes=len(entries); drifting=n_state('drifting')",
    params=("since", "as_of"),
)
def defect_cusum_board(
    session: Session, *, as_of: date, months: int = 6
) -> dict[str, object]:
    """Cumulative-sum drift per defect code over recent inspected months.

    The first half of the window sets each code's baseline monthly
    mean; later months accumulate deviations from that baseline. A
    CUSUM above twice the baseline means recent months run
    persistently hot, not one bad lot. Codes with under three months
    of history are named but cannot drift against themselves.
    """
    if not 2 <= months <= 24:
        raise out_of_range("months must be between 2 and 24", field="months")
    since = (as_of.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    return {"months": months, "since": since.isoformat()}
