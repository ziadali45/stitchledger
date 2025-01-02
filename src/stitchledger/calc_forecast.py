"""Forecast arithmetic for order-book and fabric-demand planning.

Buyers revise quantities late and fabric lead times are long, so the
forecast behind a fabric commitment must state its method and its
measured error. These calculators run the named method over the
stated history list and report error beside the forecast, never a
bare number a planner cannot challenge.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    d,
    decimal_list,
    grouped,
    paired_lengths,
    pct,
    positive,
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


@C("monthly_history:t season_length:i=12")
def seasonal_index(values: Values) -> dict[str, object]:
    """Seasonal index per calendar slot from whole years of history.

    Each slot's average demand over the stated years is divided by
    the grand average, so a peak-season index of 1.40 tells fabric
    planning to book forty percent over the average month. Partial
    years refuse: a missing December would fake a quiet peak.
    """
    history = decimal_list(values, "monthly_history")
    season = positive_int(values, "season_length")
    if season < 2 or len(history) % season or len(history) < season * 2:
        raise unusable("out_of_range", "monthly_history must hold at least two whole seasons")
    grand = sum(history, Decimal(0)) / len(history)
    if grand <= 0:
        raise unusable("out_of_range", "monthly_history average must be positive")
    years = len(history) // season
    indices = [sum(history[slot::season], Decimal(0)) / years / grand for slot in range(season)]
    seasonal_index_peak = max(range(season), key=lambda slot: indices[slot])
    trough = min(range(season), key=lambda slot: indices[slot])
    return {
        "seasons": years,
        "season_length": season,
        "indices": ",".join(str(v.quantize(index, "0.0001")) for index in indices),
        "peak_slot": seasonal_index_peak + 1,
        "peak_index": v.quantize(indices[seasonal_index_peak], "0.0001"),
        "trough_slot": trough + 1,
        "trough_index": v.quantize(indices[trough], "0.0001"),
        "peak_to_trough_ratio": v.quantize(indices[seasonal_index_peak] / indices[trough], "0.0001")
        if indices[trough] > 0
        else None,
        "verdict": "seasonal" if indices[seasonal_index_peak] > Decimal("1.2") else "flat_year",
    }


@C("demand_history:t alpha_bp:bp=2000")
def croston_intermittent(values: Values) -> dict[str, object]:
    """Croston forecast for intermittent trim and spare-part demand.

    Demand size and the interval between demands smooth separately,
    because averaging long zero runs understates the size of the next
    actual order. The forecast is size over interval per period.
    """
    history = decimal_list(values, "demand_history")
    alpha = bp_frac(values, "alpha_bp")
    if not 0 < alpha < 1:
        raise unusable("out_of_range", "alpha_bp must be between 1 and 9999", field="alpha_bp")
    nonzero = [slot for slot, demand in enumerate(history) if demand > 0]
    if len(nonzero) < 2:
        raise unusable("out_of_range", "demand_history needs at least two nonzero periods")
    size = history[nonzero[0]]
    interval = Decimal(nonzero[1] - nonzero[0])
    previous = nonzero[0]
    for slot in nonzero[1:]:
        size = alpha * history[slot] + (1 - alpha) * size
        croston_intermittent_gap = Decimal(slot - previous)
        interval = alpha * croston_intermittent_gap + (1 - alpha) * interval
        previous = slot
    periods_since = len(history) - 1 - nonzero[-1]
    return {
        "periods": len(history),
        "demand_periods": len(nonzero),
        "smoothed_size": v.quantize(size),
        "smoothed_interval": v.quantize(interval),
        "forecast_per_period": v.quantize(size / interval),
        "periods_since_demand": periods_since,
        "verdict": "due" if Decimal(periods_since) >= interval else "waiting",
    }


@C("forecast error_std z=1.96")
def prediction_interval(values: Values) -> dict[str, object]:
    """Prediction interval around a point forecast from its error spread.

    Fabric booked at the upper bound covers the stated service level;
    the width against the forecast itself says whether the forecast
    is precise enough to commit greige fabric or only yarn.
    """
    point = d(values, "forecast")
    spread = positive(values, "error_std")
    z_score = d(values, "z")
    if z_score <= 0:
        raise unusable("out_of_range", "z must be positive", field="z")
    half_width = z_score * spread
    lower = max(point - half_width, Decimal(0))
    upper = point + half_width
    return {
        "forecast": v.quantize(point),
        "lower_bound": v.quantize(lower),
        "upper_bound": v.quantize(upper),
        "half_width": v.quantize(half_width),
        "width_pct_of_forecast": pct(upper - lower, point) if point > 0 else None,
        "verdict": "commit_fabric" if point > 0 and half_width <= point / 4 else "commit_yarn_only",
    }


@C("buyer_means:t buyer_stds:t correlation_bp:bp=0")
def demand_pooling(values: Values) -> dict[str, object]:
    """Pooled safety stock across buyers sharing one fabric.

    Independent buyer demands partly cancel, so pooled standard
    deviation grows slower than the sum; stated correlation claws
    some of that back when buyers peak in the same season. The
    saving against separate buffers is the pooling case in pieces.
    """
    means = decimal_list(values, "buyer_means")
    stds = decimal_list(values, "buyer_stds")
    buyers = paired_lengths(means, stds, "buyer_means/buyer_stds")
    correlation = bp_frac(values, "correlation_bp")
    variance = sum((std * std for std in stds), Decimal(0))
    cross = Decimal(0)
    for left in range(buyers):
        for right in range(left + 1, buyers):
            cross += 2 * correlation * stds[left] * stds[right]
    pooled_std = Decimal(str(math.sqrt(float(variance + cross))))
    separate_std = sum(stds, Decimal(0))
    return {
        "buyers": buyers,
        "pooled_mean": v.quantize(sum(means, Decimal(0))),
        "pooled_std": v.quantize(pooled_std),
        "separate_std_total": v.quantize(separate_std),
        "buffer_saved_pieces": v.quantize(separate_std - pooled_std),
        "buffer_saved_pct": pct(separate_std - pooled_std, separate_std)
        if separate_std > 0
        else None,
        "verdict": "pool" if pooled_std < separate_std else "no_benefit",
    }


FORECAST_CALCS: tuple[Calc, ...] = C.calcs
