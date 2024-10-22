"""Exact outcomes for forecast calculators over stated history lists."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_exponential_smoothing_level_and_error() -> None:
    # Alpha 0.5 over 100,120,110,130: level walks 100 -> 110 -> 110 -> 120.
    params = {"history": "100,120,110,130", "alpha_bp": "5000", "horizon": "2"}
    result = run_calc("exponential-smoothing", params)
    assert str(result["level"]) == "120.00"
    assert str(result["horizon_total"]) == "240.00"
    assert str(result["mean_absolute_error"]) == "13.33"
    assert str(result["mape_pct"]) == "10.68"
    assert result["verdict"] == "stable"
    short = {"history": "100,120", "alpha_bp": "5000"}
    assert_calc_refusal("exponential-smoothing", short, "out_of_range")
    bad_alpha = {"history": "100,120,110", "alpha_bp": "0"}
    assert_calc_refusal("exponential-smoothing", bad_alpha, "out_of_range")


def test_holt_trend_forecast_follows_slope() -> None:
    params = {"history": "100,110,120,130", "alpha_bp": "5000", "beta_bp": "5000"}
    result = run_calc("holt-trend-forecast", params)
    assert str(result["level"]) == "130.00"
    assert str(result["trend_per_period"]) == "10.00"
    assert str(result["forecast_at_horizon"]) == "140.00"
    assert result["verdict"] == "growing"
    shrinking = {**params, "history": "130,120,110,100", "horizon": "3"}
    down = run_calc("holt-trend-forecast", shrinking)
    assert down["verdict"] == "shrinking"
    assert str(down["forecast_at_horizon"]) == "70.00"
    below_zero = {**params, "history": "40,30,20,10", "horizon": "3"}
    assert_calc_refusal("holt-trend-forecast", below_zero, "forecast_below_zero")


def test_forecast_error_bias_and_tracking_signal() -> None:
    # Errors +10,+20,+10: bias and MAE both 13.33, tracking signal 3.
    result = run_calc("forecast-error", {"actual": "100,120,110", "forecast": "90,100,100"})
    assert str(result["bias_per_period"]) == "13.33"
    assert str(result["mean_absolute_error"]) == "13.33"
    assert str(result["mape_pct"]) == "11.92"
    assert str(result["tracking_signal"]) == "3.00"
    assert result["verdict"] == "in_control"
    biased = run_calc(
        "forecast-error", {"actual": "100,100,100,100,100,100", "forecast": "80,80,80,80,80,80"}
    )
    assert biased["verdict"] == "method_biased"
    mismatch = {"actual": "100,120", "forecast": "90"}
    assert_calc_refusal("forecast-error", mismatch, "length_mismatch")
