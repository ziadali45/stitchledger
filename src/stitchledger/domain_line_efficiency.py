"""Line efficiency trend with a learning-curve forecast mode.

``sewing-line efficiency-trend`` keeps its stored trend board by
default. ``mode=forecast`` answers the forward question over the
same production entries: as a line accumulates pieces, is its
efficiency learning, plateauing or slipping, and what output does
that curve deliver over the next horizon?

Efficiency is earned minutes over attended minutes, as the one-day
board states it: earned minutes use each purchase order's style SMV
(aggregated per style, never through a float), attended minutes are
the day's largest ``operators_present`` times the shift length. A
day with production but no operators present has no efficiency; it
is counted as excluded, never credited at an invented attendance.

The learning curve is the power law ``efficiency = a *
cumulative_pieces ** b`` fitted by least squares on log-log points,
one per usable day at the cumulative volume through that day
(production before the window counts toward the volume already
learned on). ``2 ** b - 1`` is the gain per doubling of volume.
Logarithms and powers are Decimal at fifty-digit precision; display
rounding is half-up once and never decides a state. Beside the
curve, the exact least-squares slope of daily efficiency percent
per calendar day and the log-space R-squared are stated, so a fit
cannot hide a recent slide or its own weakness.

The forecast walks forward day by day, each day credited at the
efficiency for the cumulative volume entering it -- conservative,
and free of any implicit equation -- at the most recent usable
day's attendance and the window's blended SMV. Forecast defects
carry the window defect rate forward. A curve predicting above two
hundred percent is not a credible staffing plan: the walk stops
before that day, the line is named ``implausible`` and totals cover
only the days forecast, rather than clamping the curve.
``days_to_target`` extends the walk up to a year; a non-positive
exponent below target never arrives, and the analytic extra pieces
needed are stated either way. Nothing is written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction

from stitchledger import validate as v
from stitchledger.domain_trend_boards import line_efficiency_trend
from stitchledger.errors import refuse
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session, row_decimal, row_int

MIN_WINDOW_DAYS = 3
MAX_WINDOW_DAYS = 60
MAX_HORIZON_DAYS = 90
TARGET_SEARCH_DAYS = 365
MIN_FIT_DAYS = 3
# An exponent inside this band is a plateau: at 0.02 the gain per
# doubling of cumulative volume is under 1.4 percent.
PLATEAU_BAND = Decimal("0.02")
# Declared credibility ceiling for a forecast day, in percent.
PLAUSIBLE_MAX_PCT = Decimal(200)

_FORECAST_DEFAULTS: dict[str, object] = {"horizon_days": 14, "target_efficiency_pct": "85"}


def _q2(value: Decimal) -> str:
    return str(v.quantize(value))


def _q4(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _fraction_text(value: Fraction, places: str = "0.01") -> str:
    """Exact rational as display text, half-up at stated places."""
    with localcontext() as context:
        context.prec = 50
        return str(v.quantize(Decimal(value.numerator) / value.denominator, places))


@dataclass
class _Day:
    entry_date: date
    produced: int = 0
    defects: int = 0
    operators: int = 0
    earned: Decimal = Decimal(0)

    @property
    def usable(self) -> bool:
        return self.produced > 0 and self.operators > 0 and self.earned > 0


@dataclass
class _Line:
    code: str
    status: str
    operators: int
    shift_minutes: int
    prior_produced: int = 0
    days: list[_Day] = field(default_factory=list)


@dataclass
class _Fit:
    intercept: Decimal  # ln(a)
    exponent: Decimal  # b
    r_squared: Decimal


def _fit(points: list[tuple[int, Fraction]]) -> _Fit:
    """Least squares of ln(efficiency) on ln(cumulative pieces)."""
    with localcontext() as context:
        context.prec = 50
        xs = [Decimal(cumulative).ln() for cumulative, _ in points]
        ys = [(Decimal(eff.numerator) / eff.denominator).ln() for _, eff in points]
        count = Decimal(len(points))
        mean_x = sum(xs, Decimal(0)) / count
        mean_y = sum(ys, Decimal(0)) / count
        sxx = sum(((x - mean_x) ** 2 for x in xs), Decimal(0))
        sxy = sum(((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)), Decimal(0))
        syy = sum(((y - mean_y) ** 2 for y in ys), Decimal(0))
        if len(set(ys)) == 1:
            # No movement in efficiency: the flat curve is exact,
            # exponent zero and R-squared one, rather than whatever
            # rounding the means left in the sums of squares.
            return _Fit(intercept=ys[0], exponent=Decimal(0), r_squared=Decimal(1))
        exponent = sxy / sxx
        intercept = mean_y - exponent * mean_x
        r_squared = (sxy * sxy) / (sxx * syy)
        return _Fit(intercept=intercept, exponent=exponent, r_squared=r_squared)


def _efficiency_at(fit: _Fit, cumulative: Decimal) -> Decimal:
    """Fitted efficiency fraction at a cumulative volume.

    A log-efficiency past ln(1000) is returned as that bound: every
    caller only compares it with the target and the plausibility
    ceiling, both far below, and the bound keeps a steep fitted
    curve from overflowing Decimal instead of being named
    implausible. The bound itself is never reported as a forecast.
    """
    with localcontext() as context:
        context.prec = 50
        log_efficiency = fit.intercept + fit.exponent * cumulative.ln()
        return Decimal(1000) if log_efficiency > Decimal(1000).ln() else log_efficiency.exp()


def _slope_pct_per_day(days: list[tuple[int, Fraction]]) -> Fraction:
    """Exact least-squares slope of efficiency percent on day offset."""
    count = len(days)
    mean_x = Fraction(sum(offset for offset, _ in days), count)
    mean_y = sum((eff * 100 for _, eff in days), Fraction(0)) / count
    sxx = sum(((Fraction(o) - mean_x) ** 2 for o, _ in days), Fraction(0))
    sxy = sum(((Fraction(o) - mean_x) * (eff * 100 - mean_y) for o, eff in days), Fraction(0))
    return sxy / sxx


def _confidence(usable_days: int, r_squared: Decimal) -> str:
    if usable_days >= 10 and r_squared >= Decimal("0.8"):
        return "higher"
    if usable_days >= 5 and r_squared >= Decimal("0.5"):
        return "moderate"
    return "low"


def _load_lines(session: Session, as_of: date, window: int) -> list[_Line]:
    window_start = as_of - timedelta(days=window - 1)
    lines: dict[str, _Line] = {}
    for row in session.fetchall(
        "SELECT code, status, operators, shift_minutes FROM sewing_lines ORDER BY code", ()
    ):
        line = _Line(
            code=str(row["code"]),
            status=str(row["status"]),
            operators=row_int(row, "operators"),
            shift_minutes=row_int(row, "shift_minutes"),
        )
        lines[line.code] = line
    for row in session.fetchall(
        "SELECT sl.code AS line, COALESCE(SUM(pe.produced), 0) AS produced"
        " FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id"
        " WHERE pe.entry_date < ? GROUP BY sl.code",
        (window_start.isoformat(),),
    ):
        lines[str(row["line"])].prior_produced = row_int(row, "produced")
    # Grouped by style SMV so earned minutes stay exact Decimals;
    # a mixed-style day is never credited at one blended rate here.
    daily: dict[tuple[str, str], _Day] = {}
    for row in session.fetchall(
        "SELECT sl.code AS line, pe.entry_date, st.smv_minutes,"
        " SUM(pe.produced) AS produced, SUM(pe.defects) AS defects,"
        " MAX(pe.operators_present) AS operators"
        " FROM production_entries pe"
        " JOIN sewing_lines sl ON sl.id = pe.line_id"
        " JOIN purchase_orders po ON po.id = pe.po_id"
        " JOIN styles st ON st.id = po.style_id"
        " WHERE pe.entry_date >= ? AND pe.entry_date <= ?"
        " GROUP BY sl.code, pe.entry_date, st.smv_minutes"
        " ORDER BY sl.code, pe.entry_date",
        (window_start.isoformat(), as_of.isoformat()),
    ):
        key = (str(row["line"]), str(row["entry_date"]))
        day = daily.get(key)
        if day is None:
            day = _Day(entry_date=date.fromisoformat(key[1]))
            daily[key] = day
            lines[key[0]].days.append(day)
        produced = row_int(row, "produced")
        day.produced += produced
        day.defects += row_int(row, "defects")
        day.operators = max(day.operators, row_int(row, "operators"))
        day.earned += Decimal(produced) * row_decimal(row, "smv_minutes")
    return list(lines.values())


def _forecast_line(
    line: _Line, *, as_of: date, window_start: date, horizon: int, target_pct: Decimal
) -> tuple[Payload, Decimal | None]:
    usable = [day for day in line.days if day.usable]
    excluded = [day for day in line.days if not day.usable and day.produced > 0]
    window_produced = sum(day.produced for day in usable)
    window_defects = sum(day.defects for day in usable)
    earned = sum((day.earned for day in usable), Decimal(0))
    attended = sum(day.operators * line.shift_minutes for day in usable)
    cumulative = line.prior_produced + sum(day.produced for day in line.days)
    row: Payload = {
        "line": line.code,
        "status": line.status,
        "operators": line.operators,
        "shift_minutes": line.shift_minutes,
        "days_observed": len(line.days),
        "usable_days": len(usable),
        "excluded_days": len(excluded),
        "excluded_produced": sum(day.produced for day in excluded),
        "window_produced": window_produced,
        "window_defects": window_defects,
        "window_dhu": (
            _q2(Decimal(window_defects * 100) / window_produced) if window_produced else None
        ),
        "earned_minutes": _q2(earned),
        "attended_minutes": attended,
        "window_efficiency_pct": (_q2(earned * 100 / attended) if attended else None),
        "cumulative_produced": cumulative,
        "target_efficiency_pct": _q2(target_pct),
    }
    if len(usable) < MIN_FIT_DAYS:
        row.update(state="insufficient_data", confidence="none", forecast_days=0)
        for name in (
            "latest_efficiency_pct",
            "slope_pct_per_day",
            "learning_exponent",
            "gain_per_doubling_pct",
            "fit_r_squared",
            "blended_smv_minutes",
            "forecast_operators",
            "forecast_produced",
            "forecast_good_pieces",
            "forecast_avg_daily",
            "forecast_efficiency_pct",
            "forecast_end_efficiency_pct",
            "meets_target",
            "days_to_target",
            "target_date",
            "extra_pieces_to_target",
        ):
            row[name] = None
        return row, None

    # One log-log point per usable day at the volume through that
    # day; excluded production still adds to the volume learned on.
    points: list[tuple[int, Fraction]] = []
    slope_days: list[tuple[int, Fraction]] = []
    running = line.prior_produced
    for day in line.days:
        running += day.produced
        if day.usable:
            efficiency = Fraction(day.earned) / (day.operators * line.shift_minutes)
            points.append((running, efficiency))
            slope_days.append(((day.entry_date - window_start).days, efficiency))
    fit = _fit(points)
    latest = usable[-1]
    latest_efficiency = Fraction(latest.earned) / (latest.operators * line.shift_minutes)
    blended_smv = earned / window_produced
    forecast_operators = latest.operators
    capacity = Decimal(forecast_operators * line.shift_minutes) / blended_smv

    with localcontext() as context:
        context.prec = 50
        # A steeper exponent than this has no displayable gain; the
        # exponent itself is still stated and the walk still stops
        # at the plausibility ceiling.
        gain_per_doubling = (Decimal(2) ** fit.exponent - 1) * 100 if fit.exponent <= 300 else None
        target_fraction = target_pct / 100
        fitted_now = _efficiency_at(fit, Decimal(cumulative))
        # Analytic volume at which the curve reaches the target;
        # only a rising curve below target needs extra pieces.
        if fitted_now >= target_fraction:
            extra_pieces: Decimal | None = Decimal(0)
        elif fit.exponent > 0:
            log_needed = (target_fraction.ln() - fit.intercept) / fit.exponent
            # A near-flat curve needs an astronomical volume; state
            # no figure rather than overflowing on one nobody can sew.
            extra_pieces = (
                log_needed.exp() - cumulative if log_needed <= Decimal(10**15).ln() else None
            )
        else:
            extra_pieces = None

        forecast_produced = Decimal(0)
        forecast_days = 0
        end_efficiency: Decimal | None = None
        implausible = False
        days_to_target: int | None = 0 if fitted_now >= target_fraction else None
        volume = Decimal(cumulative)
        for step in range(1, max(horizon, TARGET_SEARCH_DAYS) + 1):
            efficiency = _efficiency_at(fit, volume)
            if days_to_target is None and efficiency >= target_fraction:
                days_to_target = step
            if efficiency * 100 > PLAUSIBLE_MAX_PCT:
                implausible = step <= horizon
                break
            produced = efficiency * capacity
            if step <= horizon:
                forecast_produced += produced
                forecast_days = step
                end_efficiency = efficiency
            volume += produced
            if step >= horizon and days_to_target is not None:
                break

    if implausible:
        state = "implausible"
    elif fit.exponent < -PLATEAU_BAND:
        state = "declining"
    elif fit.exponent > PLATEAU_BAND:
        state = "learning"
    else:
        state = "plateau"
    forecast_defects = (
        forecast_produced * window_defects / window_produced if window_produced else Decimal(0)
    )
    row.update(
        state=state,
        confidence=_confidence(len(usable), fit.r_squared),
        latest_efficiency_pct=_fraction_text(latest_efficiency * 100),
        slope_pct_per_day=_fraction_text(_slope_pct_per_day(slope_days), "0.0001"),
        learning_exponent=_q4(fit.exponent),
        gain_per_doubling_pct=_q2(gain_per_doubling) if gain_per_doubling is not None else None,
        fit_r_squared=_q4(fit.r_squared),
        blended_smv_minutes=_q4(blended_smv),
        forecast_operators=forecast_operators,
        forecast_days=forecast_days,
        forecast_produced=_q2(forecast_produced),
        forecast_good_pieces=_q2(forecast_produced - forecast_defects),
        forecast_avg_daily=(_q2(forecast_produced / forecast_days) if forecast_days else None),
        forecast_efficiency_pct=(
            _q2(forecast_produced * 100 / (capacity * forecast_days)) if forecast_days else None
        ),
        forecast_end_efficiency_pct=(
            _q2(end_efficiency * 100) if end_efficiency is not None else None
        ),
        meets_target=(end_efficiency is not None and end_efficiency * 100 >= target_pct),
        days_to_target=days_to_target,
        target_date=(
            (as_of + timedelta(days=days_to_target)).isoformat()
            if days_to_target is not None
            else None
        ),
        extra_pieces_to_target=_q2(extra_pieces) if extra_pieces is not None else None,
    )
    return row, forecast_produced


def line_efficiency_forecast(
    session: Session,
    *,
    as_of: date,
    window_days: int = 14,
    horizon_days: int = 14,
    target_efficiency_pct: str = "85",
) -> Payload:
    """Learning-curve forecast per sewing line; writes nothing."""
    window = v.require_range(
        v.parse_int(window_days, "window_days"), "window_days", MIN_WINDOW_DAYS, MAX_WINDOW_DAYS
    )
    horizon = v.require_range(
        v.parse_int(horizon_days, "horizon_days"), "horizon_days", 1, MAX_HORIZON_DAYS
    )
    target_pct = v.decimal_range(target_efficiency_pct, "target_efficiency_pct", "0", "200")
    window_start = as_of - timedelta(days=window - 1)
    forecast = [
        _forecast_line(
            line, as_of=as_of, window_start=window_start, horizon=horizon, target_pct=target_pct
        )
        for line in _load_lines(session, as_of, window)
    ]
    rows = [row for row, _ in forecast]
    states = [str(row["state"]) for row in rows]
    below_target = sum(
        1
        for row in rows
        if row["state"] not in ("insufficient_data", "implausible") and not row["meets_target"]
    )
    if "declining" in states:
        verdict = "efficiency_declining"
    elif "implausible" in states:
        verdict = "forecast_implausible"
    elif below_target:
        verdict = "efficiency_below_target"
    elif "insufficient_data" in states or not rows:
        verdict = "forecast_insufficient_data"
    else:
        verdict = "efficiency_forecast_ok"
    forecast_total = sum((total for _, total in forecast if total is not None), Decimal(0))
    return board_payload(
        as_of,
        rows,
        verdict,
        mode="forecast",
        window_days=window,
        horizon_days=horizon,
        target_efficiency_pct=_q2(target_pct),
        lines=len(rows),
        learning=states.count("learning"),
        plateau=states.count("plateau"),
        declining=states.count("declining"),
        implausible=states.count("implausible"),
        insufficient_data=states.count("insufficient_data"),
        below_target=below_target,
        forecast_produced=_q2(forecast_total),
    )


def line_efficiency_trend_or_forecast(
    session: Session,
    *,
    as_of: date,
    window_days: int = 14,
    mode: str = "trend",
    horizon_days: int = 14,
    target_efficiency_pct: str = "85",
) -> Payload:
    """Line efficiency trend, or its learning forecast in forecast mode.

    The default mode is the trend board unchanged; stating a
    forecast-only parameter there refuses rather than silently
    ignoring it, so a mistyped mode cannot answer the wrong question.
    """
    stated = {"horizon_days": horizon_days, "target_efficiency_pct": target_efficiency_pct}
    if mode == "trend":
        ignored = [name for name, value in stated.items() if value != _FORECAST_DEFAULTS[name]]
        if ignored:
            refuse(
                "bad_requirement", f"{', '.join(ignored)} need mode=forecast", parameters=ignored
            )
        return line_efficiency_trend(session, as_of=as_of, window_days=window_days)
    if mode != "forecast":
        refuse("bad_requirement", f"mode must be trend or forecast, got {mode!r}")
    return line_efficiency_forecast(
        session,
        as_of=as_of,
        window_days=window_days,
        horizon_days=horizon_days,
        target_efficiency_pct=target_efficiency_pct,
    )


__all__ = ["line_efficiency_forecast", "line_efficiency_trend_or_forecast"]
