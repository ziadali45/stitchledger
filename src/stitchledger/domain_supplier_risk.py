"""Supplier scorecard depth: delivery, quality and price trend forecast.

The stored scorecard (:mod:`stitchledger.domain_supplier`) judges a
supplier by rolls already inspected. It cannot see lead time or
price: no table stores a promised delivery date or a per-supplier
price, so inventing those series from roll rows would fake a signal.
Forecast mode therefore takes the three histories as caller-stated
period series -- mean delivery days, defect/rejection percent and
unit price in cents, oldest first, one value per period -- and
projects each with an exact-Decimal least-squares trend. The stored
scorecard still runs first, so an unknown supplier refuses exactly
as before and the forecast sits beside the inspection record rather
than replacing it. Nothing is written.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from stitchledger import validate as v
from stitchledger.domain_supplier import supplier_scorecard
from stitchledger.errors import fail, out_of_range
from stitchledger.render import Payload
from stitchledger.store import Session

# One home for the dimension policy: field, unit, admissible range
# (low exclusive unless ``low_inclusive``), and the composite weight.
# Quality carries the largest weight because a rejected roll stops a
# cutting plan outright; delivery next, price last, since a price
# rise can still be negotiated while late or bad fabric cannot.
_DIMENSIONS = (
    ("delivery_days", "days", Decimal(0), Decimal(3650), False, Decimal("0.35")),
    ("quality_pct", "percent", Decimal(0), Decimal(100), True, Decimal("0.40")),
    ("price_cents", "cents", Decimal(0), Decimal(10_000_000), False, Decimal("0.25")),
)

_MIN_PERIODS = 3
_MAX_PERIODS = 36
_MAX_HORIZON = 12
# A dimension whose horizon-end forecast is at least this much worse
# than its last observation is a risk on its own; the weighted
# composite reaches risk sooner when several dimensions drift together.
_RISK_CHANGE_PCT = Decimal(10)
_RISK_COMPOSITE_PCT = Decimal(5)
# Normal-approximation multiplier for the prediction interval. It is
# stated, not hidden: with few periods the interval is indicative,
# and the residual scale beside it shows how noisy the fit was.
_INTERVAL_Z = Decimal("1.96")


def _q4(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _q2(value: Decimal) -> str:
    return str(v.quantize(value))


@dataclass(frozen=True)
class _Trend:
    """One dimension's fitted trend and horizon projection."""

    field: str
    unit: str
    weight: Decimal
    values: tuple[Decimal, ...]
    mean: Decimal
    slope: Decimal
    intercept: Decimal
    r_squared: Decimal
    residual_rmse: Decimal
    max_abs_residual: Decimal
    forecasts: tuple[tuple[Decimal, Decimal, Decimal], ...]
    change_vs_last_pct: Decimal | None
    periods_to_ten_pct_worse: int | None
    out_of_range_forecast: bool

    @property
    def direction(self) -> str:
        # Every dimension is lower-is-better, so a positive slope is
        # adverse by definition; materiality is judged on the
        # forecast change, not by rounding the slope away here.
        if self.slope > 0:
            return "adverse"
        if self.slope < 0:
            return "improving"
        return "flat"

    def row(self) -> Payload:
        return {
            "dimension": self.field,
            "unit": self.unit,
            "weight_pct": _q2(self.weight * 100),
            "observations": [_q4(value) for value in self.values],
            "mean": _q4(self.mean),
            "first": _q4(self.values[0]),
            "last": _q4(self.values[-1]),
            "slope_per_period": _q4(self.slope),
            "intercept": _q4(self.intercept),
            "slope_pct_of_mean": (_q2(self.slope * 100 / self.mean) if self.mean != 0 else None),
            "r_squared": _q4(self.r_squared),
            "residual_rmse": _q4(self.residual_rmse),
            "max_abs_residual": _q4(self.max_abs_residual),
            "direction": self.direction,
            "forecasts": [
                {
                    "period_offset": offset,
                    "forecast": _q4(point),
                    "lower_95": _q4(lower),
                    "upper_95": _q4(upper),
                }
                for offset, (point, lower, upper) in enumerate(self.forecasts, start=1)
            ],
            "forecast_end": _q4(self.forecasts[-1][0]),
            "change_vs_last_pct": (
                _q2(self.change_vs_last_pct) if self.change_vs_last_pct is not None else None
            ),
            "periods_to_10pct_worse": self.periods_to_ten_pct_worse,
            "out_of_range_forecast": self.out_of_range_forecast,
        }


def _parse_series(
    raw: object, field: str, low: Decimal, high: Decimal, low_inclusive: bool
) -> tuple[Decimal, ...]:
    """One comma-separated period series, oldest first, range-checked."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        fail("missing_series", f"{field} series is required in forecast mode", field=field)
    text = v.require_text(raw, field, max_len=2000)
    values: list[Decimal] = []
    for entry in text.split(","):
        if not entry.strip():
            fail("bad_series", f"{field} contains an empty period value", field=field)
        value = v.parse_decimal(entry.strip(), field)
        below = value < low if low_inclusive else value <= low
        if below or value > high:
            bound = f"{low}..{high}" if low_inclusive else f"({low}, {high}]"
            raise out_of_range(f"{field} values must be in {bound}, got {value}", field=field)
        values.append(value)
    if not _MIN_PERIODS <= len(values) <= _MAX_PERIODS:
        raise out_of_range(
            f"{field} needs {_MIN_PERIODS}..{_MAX_PERIODS} periods, got {len(values)}", field=field
        )
    return tuple(values)


def _fit(
    field: str, unit: str, weight: Decimal, values: tuple[Decimal, ...], high: Decimal, horizon: int
) -> _Trend:
    """Least-squares trend over period index 0..n-1, exact Decimal.

    Forecasts are reported raw: a projection that leaves the
    dimension's physical range (quality above 100%, a non-positive
    lead time or price) is flagged, never silently clamped, because
    the overshoot itself is the warning.
    """
    n = len(values)
    with localcontext() as ctx:
        ctx.prec = 50
        x_mean = Decimal(n - 1) / 2
        mean = sum(values, Decimal(0)) / n
        sxx = sum((Decimal(i) - x_mean) ** 2 for i in range(n))
        sxy = sum((Decimal(i) - x_mean) * (value - mean) for i, value in enumerate(values))
        slope = sxy / sxx
        intercept = mean - slope * x_mean
        residuals = tuple(value - (intercept + slope * i) for i, value in enumerate(values))
        ss_res = sum((residual**2 for residual in residuals), Decimal(0))
        ss_tot = sum(((value - mean) ** 2 for value in values), Decimal(0))
        # A constant series is fitted perfectly; R-squared is declared
        # 1 there rather than dividing by a zero total variance.
        r_squared = Decimal(1) - ss_res / ss_tot if ss_tot else Decimal(1)
        # Residual standard error with n-2 degrees of freedom drives
        # the prediction interval; RMSE (over n) is the plainer
        # typical miss reported beside it.
        std_error = (ss_res / (n - 2)).sqrt()
        forecasts: list[tuple[Decimal, Decimal, Decimal]] = []
        for offset in range(1, horizon + 1):
            x = Decimal(n - 1 + offset)
            point = intercept + slope * x
            leverage = (Decimal(1) + Decimal(1) / n + (x - x_mean) ** 2 / sxx).sqrt()
            half = _INTERVAL_Z * std_error * leverage
            forecasts.append((point, point - half, point + half))
        last = values[-1]
        change = (forecasts[-1][0] - last) * 100 / last if last != 0 else None
        periods_to_worse: int | None = None
        if slope > 0:
            # First future period whose point forecast strictly
            # exceeds last + 10%: solve intercept + slope*x = 1.1*last
            # and step to the next whole period past the crossing.
            crossing = (last * Decimal("1.1") - intercept) / slope
            periods_to_worse = max(1, int(crossing - (n - 1)) + 1)
        out_of_range = (
            any(point > high or point <= 0 for point, _lower, _upper in forecasts)
            if field != "quality_pct"
            else any(point > high or point < 0 for point, _lower, _upper in forecasts)
        )
        return _Trend(
            field=field,
            unit=unit,
            weight=weight,
            values=values,
            mean=mean,
            slope=slope,
            intercept=intercept,
            r_squared=r_squared,
            residual_rmse=(ss_res / n).sqrt(),
            max_abs_residual=max(abs(residual) for residual in residuals),
            forecasts=tuple(forecasts),
            change_vs_last_pct=change,
            periods_to_ten_pct_worse=periods_to_worse,
            out_of_range_forecast=out_of_range,
        )


def supplier_scorecard_risk(
    session: Session,
    *,
    supplier: object,
    mode: str = "scorecard",
    delivery_days: str = "",
    quality_pct: str = "",
    price_cents: str = "",
    horizon_periods: int = 3,
) -> Payload:
    """Inspection and lab-test record for one fabric supplier.

    ``mode=scorecard`` (default) is the stored inspection record,
    unchanged. ``mode=forecast`` additionally projects caller-stated
    delivery-days, quality-percent and price-cents period series
    (comma-separated, oldest first, equal length) over
    ``horizon_periods`` with exact-Decimal least-squares trends.
    """
    chosen = v.require_choice(mode, "mode", ("scorecard", "forecast"))
    stated = {
        "delivery_days": delivery_days,
        "quality_pct": quality_pct,
        "price_cents": price_cents,
    }
    if chosen == "scorecard":
        # Forecast inputs without forecast mode would otherwise be
        # silently ignored; refuse so the caller sees the mismatch.
        supplied = [name for name, raw in stated.items() if str(raw).strip()]
        if supplied or horizon_periods != 3:
            fail(
                "forecast_requires_mode",
                "delivery/quality/price series and horizon need mode=forecast",
                fields=supplied,
            )
        return supplier_scorecard(session, supplier=supplier)

    horizon = v.require_range(
        v.parse_int(horizon_periods, "horizon_periods"), "horizon_periods", 1, _MAX_HORIZON
    )
    series = {
        field: _parse_series(stated[field], field, low, high, inclusive)
        for field, _unit, low, high, inclusive, _weight in _DIMENSIONS
    }
    lengths = {len(values) for values in series.values()}
    if len(lengths) != 1:
        fail(
            "series_length_mismatch",
            "delivery, quality and price series must cover the same periods",
            lengths={field: len(values) for field, values in series.items()},
        )

    baseline = supplier_scorecard(session, supplier=supplier)
    trends = [
        _fit(field, unit, weight, series[field], high, horizon)
        for field, unit, _low, high, _inclusive, weight in _DIMENSIONS
    ]

    # Composite deterioration: weighted horizon-end change versus the
    # last observation. A zero last value (a defect-free period) has
    # no percentage change; it is named separately and any positive
    # forecast from it is risk, since defects are appearing.
    zero_base = [
        trend.field
        for trend in trends
        if trend.change_vs_last_pct is None and trend.forecasts[-1][0] > 0
    ]
    composite = sum(
        (
            trend.weight * trend.change_vs_last_pct
            for trend in trends
            if trend.change_vs_last_pct is not None
        ),
        Decimal(0),
    )
    risk_dimensions = [
        trend.field
        for trend in trends
        if trend.out_of_range_forecast
        or trend.field in zero_base
        or (trend.change_vs_last_pct is not None and trend.change_vs_last_pct >= _RISK_CHANGE_PCT)
    ]
    watch_dimensions = [
        trend.field
        for trend in trends
        if trend.field not in risk_dimensions
        and trend.change_vs_last_pct is not None
        and trend.change_vs_last_pct > 0
    ]
    if risk_dimensions or composite >= _RISK_COMPOSITE_PCT:
        forecast_verdict = "supplier_risk"
    elif watch_dimensions or composite > 0:
        forecast_verdict = "supplier_watch"
    elif any(trend.direction == "improving" for trend in trends):
        forecast_verdict = "improving"
    else:
        forecast_verdict = "stable"

    baseline_verdict = str(baseline["verdict"])
    if forecast_verdict == "supplier_risk" or baseline_verdict == "quality_risk":
        verdict = "supplier_risk"
    elif forecast_verdict == "supplier_watch" or baseline_verdict == "watch":
        verdict = "supplier_watch"
    else:
        verdict = forecast_verdict

    return {
        "supplier": baseline["supplier"],
        "mode": "forecast",
        "verdict": verdict,
        "forecast_verdict": forecast_verdict,
        "baseline_verdict": baseline_verdict,
        "baseline": {
            key: value for key, value in baseline.items() if key not in {"supplier", "verdict"}
        },
        "periods": len(next(iter(series.values()))),
        "horizon_periods": horizon,
        "composite_change_pct": _q2(composite),
        "risk_dimensions": risk_dimensions,
        "watch_dimensions": watch_dimensions,
        "zero_base_dimensions": zero_base,
        "rows": [trend.row() for trend in trends],
    }
