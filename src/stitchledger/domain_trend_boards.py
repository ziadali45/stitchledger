"""Trend boards: line efficiency direction and defect drift.

Risk boards score the present order book; trend boards read the
recent past -- whether line efficiency is falling and whether the
defect rate is drifting by CUSUM -- so supervision acts on direction,
not only on today's snapshot."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def line_efficiency_trend(session: Session, *, as_of: date, window_days: int = 14) -> BoardResult:
    """Sewing-line output trend: recent window against the one before.

    Daily produced totals per line feed a least-squares slope over
    the recent window, and defects per hundred units compare across
    windows. A line is falling when its slope is negative and recent
    output is under ninety percent of the prior window, so one quiet
    day alone never flags a line.
    """
    if not 3 <= window_days <= 60:
        raise out_of_range("window_days must be between 3 and 60", field="window_days")
    recent_start = as_of - timedelta(days=window_days - 1)
    prior_start = recent_start - timedelta(days=window_days)
    daily_rows = session.fetchall(
        "SELECT sl.code AS line, pe.entry_date, SUM(pe.produced) AS produced,"
        " SUM(pe.defects) AS defects"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " WHERE pe.entry_date >= ? AND pe.entry_date <= ?"
        " GROUP BY sl.code, pe.entry_date ORDER BY sl.code, pe.entry_date",
        (prior_start.isoformat(), as_of.isoformat()),
    )
    by_line: dict[str, list[tuple[date, int, int]]] = {}
    for daily_row in daily_rows:
        entry_day = v.parse_date(daily_row["entry_date"], "entry_date")
        by_line.setdefault(row_text(daily_row, "line"), []).append(
            (entry_day, row_int(daily_row, "produced"), row_int(daily_row, "defects"))
        )
    trend_entries: list[Payload] = []
    for line_code in sorted(by_line):
        series = by_line[line_code]
        recent = [point for point in series if point[0] >= recent_start]
        prior = [point for point in series if point[0] < recent_start]
        recent_produced = sum(point[1] for point in recent)
        prior_produced = sum(point[1] for point in prior)
        recent_defects = sum(point[2] for point in recent)
        slope = Decimal(0)
        if len(recent) >= 2:
            xs = [Decimal((point[0] - recent_start).days) for point in recent]
            ys = [Decimal(point[1]) for point in recent]
            mean_x = sum(xs, Decimal(0)) / len(xs)
            mean_y = sum(ys, Decimal(0)) / len(ys)
            denominator = sum(((x - mean_x) ** 2 for x in xs), Decimal(0))
            if denominator:
                slope = (
                    sum(
                        ((xs[slot] - mean_x) * (ys[slot] - mean_y) for slot in range(len(xs))),
                        Decimal(0),
                    )
                    / denominator
                )
        falling = slope < 0 and prior_produced > 0 and recent_produced * 10 < prior_produced * 9
        trend_entries.append(
            {
                "line": line_code,
                "recent_produced": recent_produced,
                "prior_produced": prior_produced,
                "recent_dhu": v.quantize(Decimal(recent_defects) * 100 / recent_produced)
                if recent_produced
                else None,
                "slope_pieces_per_day": v.quantize(slope),
                "state": "falling" if falling else "rising" if slope > 0 else "flat",
            }
        )
    falling_lines = sum(
        1 for line_efficiency_entry in trend_entries if line_efficiency_entry["state"] == "falling"
    )
    return board_payload(
        as_of,
        trend_entries,
        "line_falling" if falling_lines else "lines_steady",
        window_days=window_days,
        lines=len(trend_entries),
        falling=falling_lines,
    )


def defect_cusum_board(session: Session, *, as_of: date, months: int = 6) -> BoardResult:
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
    monthly_rows = session.fetchall(
        "SELECT dr.defect_code, substr(i.inspected_date, 1, 7) AS month,"
        " SUM(dr.count) AS defects"
        " FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id"
        " WHERE i.inspected_date >= ? AND i.inspected_date <= ?"
        " AND i.inspected_date != ''"
        " GROUP BY dr.defect_code, month ORDER BY dr.defect_code, month",
        (since.isoformat(), as_of.isoformat()),
    )
    by_code: dict[str, list[tuple[str, int]]] = {}
    for monthly_row in monthly_rows:
        by_code.setdefault(row_text(monthly_row, "defect_code"), []).append(
            (row_text(monthly_row, "month"), row_int(monthly_row, "defects"))
        )
    cusum_entries: list[Payload] = []
    for defect_code in sorted(by_code):
        series = by_code[defect_code]
        counts = [Decimal(defect_cusum_count) for _, defect_cusum_count in series]
        baseline_months = max(1, len(counts) // 2)
        mean_count = sum(counts[:baseline_months], Decimal(0)) / baseline_months
        running = Decimal(0)
        peak = Decimal(0)
        for defect_cusum_count in counts[baseline_months:]:
            running += defect_cusum_count - mean_count
            peak = max(peak, running)
        drifting = len(counts) >= 3 and running > 2 * mean_count and mean_count > 0
        cusum_entries.append(
            {
                "defect_code": defect_code,
                "months_seen": len(series),
                "total_defects": int(sum(counts, Decimal(0))),
                "baseline_monthly_mean": v.quantize(mean_count),
                "cusum_end": v.quantize(running),
                "cusum_peak": v.quantize(peak),
                "latest_month": series[-1][0],
                "latest_count": series[-1][1],
                "state": "drifting" if drifting else "stable",
            }
        )
    drifting_codes = sum(
        1 for defect_cusum_entry in cusum_entries if defect_cusum_entry["state"] == "drifting"
    )
    return board_payload(
        as_of,
        cusum_entries,
        "defect_drift" if drifting_codes else "defects_stable",
        months=months,
        defect_codes=len(cusum_entries),
        drifting=drifting_codes,
    )
