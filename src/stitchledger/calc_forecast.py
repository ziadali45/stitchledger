"""Forecast arithmetic for order-book and fabric-demand planning.

Buyers revise quantities late and fabric lead times are long, so the
forecast behind a fabric commitment must state its method and its
measured error. These calculators run the named method over the
stated history list and report error beside the forecast, never a
bare number a planner cannot challenge.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    decimal_list,
    grouped,
    paired_lengths,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


@C("history:t alpha_bp:bp horizon:i=1")
def exponential_smoothing(values: Values) -> dict[str, object]:
    """Single exponential smoothing forecast from stated demand history.

    Recent months weigh alpha, older months decay geometrically; the
    one-step fitted errors over the history give the MAPE a planner
    should attach to the flat forecast this method produces.
    """
    history = decimal_list(values, "history")
    if len(history) < 3:
        raise unusable("out_of_range", "history needs at least three periods")
    alpha = bp_frac(values, "alpha_bp")
    if not 0 < alpha < 1:
        raise unusable("out_of_range", "alpha_bp must be between 1 and 9999", field="alpha_bp")
    level = history[0]
    absolute_error = Decimal(0)
    percentage_error = Decimal(0)
    scored = 0
    for actual in history[1:]:
        absolute_error += abs(actual - level)
        if actual > 0:
            percentage_error += abs(actual - level) / actual
            scored += 1
        level = alpha * actual + (1 - alpha) * level
    horizon = positive_int(values, "horizon")
    return {
        "periods": len(history),
        "level": v.quantize(level),
        "forecast_per_period": v.quantize(level),
        "horizon_total": v.quantize(level * horizon),
        "mean_absolute_error": v.quantize(absolute_error / (len(history) - 1)),
        "mape_pct": v.quantize(percentage_error * 100 / scored) if scored else None,
        "verdict": "stable" if level > 0 else "no_demand",
    }


@C("history:t alpha_bp:bp beta_bp:bp horizon:i=1")
def holt_trend_forecast(values: Values) -> dict[str, object]:
    """Holt linear-trend forecast for a growing or shrinking style.

    Level and trend smooth separately, so a style gaining orders each
    month forecasts along its slope instead of lagging it. A negative
    horizon forecast refuses: demand cannot fall below zero and the
    planner must shorten the horizon rather than book negative fabric.
    """
    history = decimal_list(values, "history")
    if len(history) < 3:
        raise unusable("out_of_range", "history needs at least three periods")
    alpha = bp_frac(values, "alpha_bp")
    beta = bp_frac(values, "beta_bp")
    if not (0 < alpha < 1 and 0 < beta < 1):
        raise unusable("out_of_range", "alpha_bp and beta_bp must be between 1 and 9999")
    level = history[0]
    trend = history[1] - history[0]
    for actual in history[1:]:
        previous_level = level
        level = alpha * actual + (1 - alpha) * (level + trend)
        trend = beta * (level - previous_level) + (1 - beta) * trend
    horizon = positive_int(values, "horizon")
    forecast = level + trend * horizon
    if forecast < 0:
        raise unusable(
            "forecast_below_zero",
            f"trend {v.quantize(trend)} per period drives the forecast below zero",
        )
    return {
        "periods": len(history),
        "level": v.quantize(level),
        "trend_per_period": v.quantize(trend),
        "forecast_at_horizon": v.quantize(forecast),
        "horizon_total": v.quantize(horizon * level + trend * horizon * (horizon + 1) / 2),
        "verdict": "growing" if trend > 0 else "shrinking" if trend < 0 else "flat",
    }


@C("actual:t forecast:t")
def forecast_error(values: Values) -> dict[str, object]:
    """Bias, MAPE and tracking signal of a stated forecast series.

    Bias says whether fabric was systematically over- or under-booked;
    the tracking signal divides cumulative error by mean absolute
    error, and beyond four the forecast method, not the month, is
    what needs replacing.
    """
    actual = decimal_list(values, "actual")
    forecast = decimal_list(values, "forecast")
    periods = paired_lengths(actual, forecast, "actual/forecast")
    errors = [actual[slot] - forecast[slot] for slot in range(periods)]
    absolute = [abs(error) for error in errors]
    mean_absolute = sum(absolute, Decimal(0)) / periods
    percentage = [abs(errors[slot]) / actual[slot] for slot in range(periods) if actual[slot] > 0]
    bias = sum(errors, Decimal(0)) / periods
    tracking = sum(errors, Decimal(0)) / mean_absolute if mean_absolute else Decimal(0)
    return {
        "periods": periods,
        "bias_per_period": v.quantize(bias),
        "mean_absolute_error": v.quantize(mean_absolute),
        "mape_pct": v.quantize(sum(percentage, Decimal(0)) * 100 / len(percentage))
        if percentage
        else None,
        "tracking_signal": v.quantize(tracking),
        "verdict": "method_biased" if abs(tracking) > 4 else "in_control",
    }


FORECAST_CALCS: tuple[Calc, ...] = C.calcs
