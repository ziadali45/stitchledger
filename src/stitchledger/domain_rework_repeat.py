"""Repeat rework board: defects that send the same bundles back twice.

Rework summary counts open pieces; repeat rework counts failure of
the fix itself -- bundles returning under the same defect code,
which is a process signal, not a volume signal. Repeat share by
defect decides where root-cause work belongs.
"""

from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise

from stitchledger import domain_analysis_common as analysis
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session, row_int, row_text

rework_repeat_board = board_row(
    "rework_repeat_board",
    "SELECT defect_code, COUNT(*) AS rework_orders,"
    " COUNT(DISTINCT bundle_id) AS bundles, SUM(quantity) AS pieces,"
    " SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_orders"
    " FROM rework_orders GROUP BY defect_code"
    " ORDER BY rework_orders DESC, defect_code",
    "defect_code=defect_code;rework_orders=rework_orders;bundles=bundles;"
    "repeat_orders=rework_orders - bundles;"
    "repeat_share_pct=pct_of(repeat_orders, rework_orders);pieces=pieces;"
    "open_orders=open_orders;"
    "state='systemic' if repeat_orders * 100 > 20 * rework_orders else 'isolated'",
    "'rework_systemic' if n_state('systemic') else 'rework_isolated'",
    "defect_codes=len(entries);systemic_defects=n_state('systemic')",
    doc="""Rework orders, distinct bundles and repeat share by defect.

    Every rework order counts, open or closed, because a closed
    repeat is still evidence the first fix failed; a repeat share
    over twenty percent is named systemic.
    """,
)


_RECURRENCE_DEFAULTS: dict[str, object] = {
    "lookback_days": 90,
    "horizon_days": 30,
    "repair_cents_per_piece": 0,
    "daily_capacity_pieces": 100,
    "watch_expected_pieces": 50,
}


def _recurrence_median_gap(gaps: list[int]) -> Fraction | None:
    """Exact median inter-arrival gap; one order states no gap."""
    ordered_gaps = sorted(gaps)
    middle_gap = len(ordered_gaps) // 2
    return (
        None
        if not ordered_gaps
        else Fraction(ordered_gaps[middle_gap])
        if len(ordered_gaps) % 2
        else Fraction(ordered_gaps[middle_gap - 1] + ordered_gaps[middle_gap], 2)
    )


def _recurrence_ceil(value: Fraction) -> int:
    """Ceiling of a nonnegative exact quantity, never a float."""
    return -(-value.numerator // value.denominator)


def _recurrence_half_up_cents(value: Fraction) -> int:
    """Exact cents rounded half-up once, on a nonnegative leg."""
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


def recurrence_forecast(
    session: Session,
    *,
    as_of: date,
    lookback_days: int = 90,
    horizon_days: int = 30,
    repair_cents_per_piece: int = 0,
    daily_capacity_pieces: int = 100,
    watch_expected_pieces: int = 50,
) -> Payload:
    """Expected repeat-rework load per defect over a stated horizon.

    The repeat board names which defects send bundles back twice;
    recurrence prices what that habit costs next. Orders opened in
    the lookback window ``(as_of - lookback_days, as_of]`` give an
    exact daily arrival rate per defect code, projected over the
    horizon at the window's exact pieces per order, so expected
    pieces are ``pieces * horizon / lookback`` with no rounding
    until display. Open pieces are the whole current queue for the
    defect, not only the window's orders, because clearance must
    clear both. Inter-arrival gaps between opened dates state the
    defect's rhythm: a defect whose silence since its last order
    already exceeds its median gap is due again, and that due-ness
    is reported beside the rate rather than blended into it.

    A defect is ``systemic`` when more than a fifth of its orders
    are repeats and the expected horizon load reaches the stated
    watch threshold; ``watch`` when the expected load reaches the
    threshold or the defect is due again by its own median gap;
    otherwise ``contained``. Expected repair cost is the exact
    expected pieces at the stated cents per piece, rounded half-up
    once on the total. Clearance days cover open plus expected
    pieces at the stated daily capacity, ceilinged exactly.
    Nothing is written: the mode reads and answers.
    """
    recurrence_lookback = v.int_range(lookback_days, "lookback_days", 1, 3660)
    recurrence_horizon = v.int_range(horizon_days, "horizon_days", 1, 366)
    recurrence_rate_cents = v.int_range(
        repair_cents_per_piece, "repair_cents_per_piece", 0, 10_000_000
    )
    recurrence_capacity = v.int_range(daily_capacity_pieces, "daily_capacity_pieces", 1, 10_000_000)
    recurrence_watch = v.int_range(watch_expected_pieces, "watch_expected_pieces", 1, 10_000_000)
    recurrence_window_start = as_of - timedelta(days=recurrence_lookback)
    recurrence_bound = (recurrence_window_start.isoformat(), as_of.isoformat())
    recurrence_rows = session.fetchall(
        "SELECT r.defect_code AS recurrence_defect,"
        " COUNT(*) AS recurrence_orders,"
        " COUNT(DISTINCT r.bundle_id) AS recurrence_bundles,"
        " SUM(r.quantity) AS recurrence_pieces,"
        " MIN(r.opened_date) AS recurrence_first_opened,"
        " MAX(r.opened_date) AS recurrence_last_opened,"
        " SUM(CASE WHEN r.closed_date <> '' THEN 1 ELSE 0 END)"
        "   AS recurrence_closed_orders,"
        " SUM(CASE WHEN r.closed_date <> ''"
        "   THEN CAST(julianday(r.closed_date) - julianday(r.opened_date)"
        "        AS INTEGER) ELSE 0 END) AS recurrence_cycle_days,"
        " COALESCE(o.open_pieces_all, 0) AS recurrence_open_pieces,"
        " COALESCE(o.open_orders_all, 0) AS recurrence_open_orders"
        " FROM rework_orders r"
        " LEFT JOIN (SELECT defect_code AS open_defect,"
        "   SUM(quantity) AS open_pieces_all, COUNT(*) AS open_orders_all"
        "   FROM rework_orders WHERE status IN ('open', 'in_progress') GROUP BY defect_code) o"
        " ON o.open_defect = r.defect_code"
        " WHERE r.opened_date > ? AND r.opened_date <= ?"
        " GROUP BY r.defect_code, o.open_pieces_all, o.open_orders_all"
        " ORDER BY r.defect_code",
        recurrence_bound,
    )
    recurrence_date_rows = session.fetchall(
        "SELECT defect_code AS rhythm_defect, opened_date AS rhythm_opened"
        " FROM rework_orders WHERE opened_date > ? AND opened_date <= ?"
        " ORDER BY defect_code, opened_date, id",
        recurrence_bound,
    )
    rhythm_dates: dict[str, list[date]] = {}
    for rhythm_row in recurrence_date_rows:
        rhythm_code = row_text(rhythm_row, "rhythm_defect")
        rhythm_day = v.parse_date(row_text(rhythm_row, "rhythm_opened"), "opened_date")
        rhythm_dates.setdefault(rhythm_code, []).append(rhythm_day)
    recurrence_entries: list[Payload] = []
    recurrence_expected_total = Fraction(0)
    recurrence_expected_orders_total = Fraction(0)
    for recurrence_row in recurrence_rows:
        defect_label = row_text(recurrence_row, "recurrence_defect")
        orders_seen = row_int(recurrence_row, "recurrence_orders")
        bundles_seen = row_int(recurrence_row, "recurrence_bundles")
        pieces_seen = row_int(recurrence_row, "recurrence_pieces")
        repeat_orders_seen = orders_seen - bundles_seen
        repeat_share = Fraction(repeat_orders_seen, orders_seen)
        expected_orders = Fraction(orders_seen * recurrence_horizon, recurrence_lookback)
        expected_pieces = Fraction(pieces_seen * recurrence_horizon, recurrence_lookback)
        recurrence_expected_total += expected_pieces
        recurrence_expected_orders_total += expected_orders
        defect_days = rhythm_dates.get(defect_label, [])
        defect_gaps = [
            (later_day - earlier_day).days for earlier_day, later_day in pairwise(defect_days)
        ]
        median_gap = _recurrence_median_gap(defect_gaps)
        last_opened_day = v.parse_date(
            row_text(recurrence_row, "recurrence_last_opened"), "opened_date"
        )
        silence_days = (as_of - last_opened_day).days
        due_again = median_gap is not None and Fraction(silence_days) > median_gap
        closed_seen = row_int(recurrence_row, "recurrence_closed_orders")
        cycle_days_seen = row_int(recurrence_row, "recurrence_cycle_days")
        mean_cycle = Fraction(cycle_days_seen, closed_seen) if closed_seen else None
        open_pieces_seen = row_int(recurrence_row, "recurrence_open_pieces")
        defect_state = analysis.verdict_of(
            (repeat_share > Fraction(1, 5) and expected_pieces >= recurrence_watch, "systemic"),
            (expected_pieces >= recurrence_watch or due_again, "watch"),
            default="contained",
        )
        recurrence_entries.append(
            {
                "defect_code": defect_label,
                "orders_in_window": orders_seen,
                "bundles_in_window": bundles_seen,
                "repeat_orders": repeat_orders_seen,
                "repeat_share_pct": analysis.fraction_text(repeat_share * 100, "0.01"),
                "pieces_in_window": pieces_seen,
                "pieces_per_order": analysis.fraction_text(
                    Fraction(pieces_seen, orders_seen), "0.01"
                ),
                "first_opened": row_text(recurrence_row, "recurrence_first_opened"),
                "last_opened": last_opened_day.isoformat(),
                "days_since_last": silence_days,
                "median_gap_days": analysis.fraction_text(median_gap, "0.01"),
                "min_gap_days": min(defect_gaps) if defect_gaps else None,
                "max_gap_days": max(defect_gaps) if defect_gaps else None,
                "due_again": due_again,
                "closed_orders": closed_seen,
                "mean_cycle_days": analysis.fraction_text(mean_cycle, "0.01"),
                "open_orders": row_int(recurrence_row, "recurrence_open_orders"),
                "open_pieces": open_pieces_seen,
                "expected_orders": analysis.fraction_text(expected_orders, "0.01"),
                "expected_pieces": analysis.fraction_text(expected_pieces, "0.01"),
                "expected_repair_cost_cents": _recurrence_half_up_cents(
                    expected_pieces * recurrence_rate_cents
                ),
                "state": defect_state,
                "_expected_sort": expected_pieces,
            }
        )
    recurrence_entries.sort(key=lambda entry: (-entry["_expected_sort"], str(entry["defect_code"])))  # type: ignore[operator]
    for ranked_entry in recurrence_entries:
        del ranked_entry["_expected_sort"]
    recurrence_open_total = analysis.total(recurrence_entries, "open_pieces")
    recurrence_cost_total = _recurrence_half_up_cents(
        recurrence_expected_total * recurrence_rate_cents
    )
    recurrence_clearance = _recurrence_ceil(
        (Fraction(recurrence_open_total) + recurrence_expected_total) / recurrence_capacity
    )
    recurrence_verdict = analysis.verdict_of(
        (not recurrence_entries, "recurrence_no_history"),
        (analysis.has_value(recurrence_entries, "state", "systemic"), "recurrence_systemic"),
        (analysis.has_value(recurrence_entries, "state", "watch"), "recurrence_watch"),
        default="recurrence_contained",
    )
    return board_payload(
        as_of,
        recurrence_entries,
        recurrence_verdict,
        mode="recurrence",
        lookback_days=recurrence_lookback,
        horizon_days=recurrence_horizon,
        window_start=recurrence_window_start.isoformat(),
        defect_codes=len(recurrence_entries),
        orders_in_window=analysis.total(recurrence_entries, "orders_in_window"),
        pieces_in_window=analysis.total(recurrence_entries, "pieces_in_window"),
        open_pieces=recurrence_open_total,
        expected_orders=analysis.fraction_text(recurrence_expected_orders_total, "0.01"),
        expected_pieces=analysis.fraction_text(recurrence_expected_total, "0.01"),
        repair_cents_per_piece=recurrence_rate_cents,
        expected_repair_cost_cents=recurrence_cost_total,
        daily_capacity_pieces=recurrence_capacity,
        clearance_days=recurrence_clearance,
        watch_expected_pieces=recurrence_watch,
        systemic_defects=analysis.names_where(
            recurrence_entries, "state", "systemic", "defect_code"
        ),
        watch_defects=analysis.names_where(recurrence_entries, "state", "watch", "defect_code"),
    )


def rework_repeat_or_recurrence(
    session: Session,
    *,
    as_of: date,
    mode: str = "repeat",
    lookback_days: int = 90,
    horizon_days: int = 30,
    watch_expected_pieces: int = 50,
    repair_cents_per_piece: int = 0,
    daily_capacity_pieces: int = 100,
) -> Payload:
    """Repeat rework by defect, or its recurrence forecast in recurrence mode.

    The default mode is the repeat board unchanged; stating a
    recurrence-only parameter there refuses rather than silently
    ignoring it, so a mistyped mode cannot answer the wrong
    question. Recurrence mode writes nothing and needs no actor
    beyond the leaf's own read permission.
    """
    recurrence_stated: dict[str, object] = {
        "lookback_days": lookback_days,
        "horizon_days": horizon_days,
        "repair_cents_per_piece": repair_cents_per_piece,
        "daily_capacity_pieces": daily_capacity_pieces,
        "watch_expected_pieces": watch_expected_pieces,
    }
    return analysis.mode_result(
        mode,
        default="repeat",
        other="recurrence",
        stated=recurrence_stated,
        defaults=_RECURRENCE_DEFAULTS,
        run_default=lambda: rework_repeat_board(session, as_of=as_of),
        run_other=lambda: recurrence_forecast(session, as_of=as_of, **recurrence_stated),  # type: ignore[arg-type]
    )


__all__ = ["recurrence_forecast", "rework_repeat_board", "rework_repeat_or_recurrence"]
