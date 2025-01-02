"""Exact outcomes for forecast calculators over stated history lists."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_exponential_smoothing_level_and_error() -> None:
    # Alpha 0.5 over 100,120,110,130: level walks 100 -> 110 -> 110 -> 120.
    exponential_smoothing_params = {
        "history": "100,120,110,130",
        "alpha_bp": "5000",
        "horizon": "2",
    }
    exponential_smoothing_result = run_calc("exponential-smoothing", exponential_smoothing_params)
    assert str(exponential_smoothing_result["level"]) == "120.00"
    assert str(exponential_smoothing_result["horizon_total"]) == "240.00"
    assert str(exponential_smoothing_result["mean_absolute_error"]) == "13.33"
    assert str(exponential_smoothing_result["mape_pct"]) == "10.68"
    assert exponential_smoothing_result["verdict"] == "stable"
    short = {"history": "100,120", "alpha_bp": "5000"}
    assert_calc_refusal("exponential-smoothing", short, "out_of_range")
    bad_alpha = {"history": "100,120,110", "alpha_bp": "0"}
    assert_calc_refusal("exponential-smoothing", bad_alpha, "out_of_range")


def test_holt_trend_forecast_follows_slope() -> None:
    holt_trend_params = {"history": "100,110,120,130", "alpha_bp": "5000", "beta_bp": "5000"}
    holt_trend_result = run_calc("holt-trend-forecast", holt_trend_params)
    assert str(holt_trend_result["level"]) == "130.00"
    assert str(holt_trend_result["trend_per_period"]) == "10.00"
    assert str(holt_trend_result["forecast_at_horizon"]) == "140.00"
    assert holt_trend_result["verdict"] == "growing"
    shrinking = {**holt_trend_params, "history": "130,120,110,100", "horizon": "3"}
    down = run_calc("holt-trend-forecast", shrinking)
    assert down["verdict"] == "shrinking"
    assert str(down["forecast_at_horizon"]) == "70.00"
    below_zero = {**holt_trend_params, "history": "40,30,20,10", "horizon": "3"}
    assert_calc_refusal("holt-trend-forecast", below_zero, "forecast_below_zero")


def test_forecast_error_bias_and_tracking_signal() -> None:
    # Errors +10,+20,+10: bias and MAE both 13.33, tracking signal 3.
    forecast_error_result = run_calc(
        "forecast-error", {"actual": "100,120,110", "forecast": "90,100,100"}
    )
    assert str(forecast_error_result["bias_per_period"]) == "13.33"
    assert str(forecast_error_result["mean_absolute_error"]) == "13.33"
    assert str(forecast_error_result["mape_pct"]) == "11.92"
    assert str(forecast_error_result["tracking_signal"]) == "3.00"
    assert forecast_error_result["verdict"] == "in_control"
    biased = run_calc(
        "forecast-error", {"actual": "100,100,100,100,100,100", "forecast": "80,80,80,80,80,80"}
    )
    assert biased["verdict"] == "method_biased"
    mismatch = {"actual": "100,120", "forecast": "90"}
    assert_calc_refusal("forecast-error", mismatch, "length_mismatch")


def test_seasonal_index_peak_and_trough() -> None:
    history = "100,200,100,200,100,200,100,200"
    seasonal_index_result = run_calc(
        "seasonal-index", {"monthly_history": history, "season_length": "4"}
    )
    assert seasonal_index_result["indices"] == "0.6667,1.3333,0.6667,1.3333"
    assert seasonal_index_result["peak_slot"] == 2
    assert str(seasonal_index_result["peak_to_trough_ratio"]) == "2.0000"
    assert seasonal_index_result["verdict"] == "seasonal"
    partial = {"monthly_history": "100,200,100", "season_length": "4"}
    assert_calc_refusal("seasonal-index", partial, "out_of_range")
    flat = run_calc(
        "seasonal-index",
        {"monthly_history": "100,100,100,100,100,100,100,100", "season_length": "4"},
    )
    assert flat["verdict"] == "flat_year"


def test_croston_intermittent_size_over_interval() -> None:
    # Demands 50, 60, 40 at gaps 3 and 2; alpha 0.5 smooths size to
    # 47.5 and interval to 2.5, forecasting 19 per period.
    croston_intermittent_params = {"demand_history": "0,50,0,0,60,0,40", "alpha_bp": "5000"}
    croston_intermittent_result = run_calc("croston-intermittent", croston_intermittent_params)
    assert str(croston_intermittent_result["smoothed_size"]) == "47.50"
    assert str(croston_intermittent_result["smoothed_interval"]) == "2.50"
    assert str(croston_intermittent_result["forecast_per_period"]) == "19.00"
    assert croston_intermittent_result["verdict"] == "waiting"
    due = run_calc("croston-intermittent", {"demand_history": "50,0,60,0,0,0", "alpha_bp": "5000"})
    assert due["verdict"] == "due"
    sparse = {"demand_history": "0,0,50,0", "alpha_bp": "5000"}
    assert_calc_refusal("croston-intermittent", sparse, "out_of_range")


def test_prediction_interval_bounds_and_verdict() -> None:
    prediction_interval_result = run_calc(
        "prediction-interval", {"forecast": "1000", "error_std": "100"}
    )
    assert str(prediction_interval_result["lower_bound"]) == "804.00"
    assert str(prediction_interval_result["upper_bound"]) == "1196.00"
    assert str(prediction_interval_result["width_pct_of_forecast"]) == "39.20"
    assert prediction_interval_result["verdict"] == "commit_fabric"
    wide = run_calc("prediction-interval", {"forecast": "1000", "error_std": "400"})
    assert wide["verdict"] == "commit_yarn_only"
    assert str(wide["lower_bound"]) == "216.00"
    assert_calc_refusal(
        "prediction-interval", {"forecast": "1000", "error_std": "100", "z": "0"}, "out_of_range"
    )


def test_demand_pooling_correlation_claws_back_saving() -> None:
    demand_pooling_params = {"buyer_means": "500,500", "buyer_stds": "100,100"}
    pooled = run_calc("demand-pooling", demand_pooling_params)
    assert str(pooled["pooled_std"]) == "141.42"
    assert str(pooled["buffer_saved_pieces"]) == "58.58"
    assert pooled["verdict"] == "pool"
    correlated = run_calc("demand-pooling", {**demand_pooling_params, "correlation_bp": "10000"})
    assert str(correlated["pooled_std"]) == "200.00"
    assert correlated["verdict"] == "no_benefit"
    mismatch = {"buyer_means": "500,500", "buyer_stds": "100"}
    assert_calc_refusal("demand-pooling", mismatch, "length_mismatch")
