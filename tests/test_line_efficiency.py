"""Learning-curve forecast mode of sewing-line efficiency-trend."""

from __future__ import annotations

from tests.conftest import Cli, small_line

AS_OF = "2026-03-25"


def _entry(factory: Cli, day: str, produced: int, operators: int, defects: int = 0) -> None:
    factory.production_entry(
        entry_date=day, hour=9, produced=produced, defects=defects, operators_present=operators
    )


def _learning(factory: Cli) -> None:
    # Style SMV 12.5, shift 480. Earned/attended: 600/3840 = 15.625%,
    # 1800/5760 = 31.25%, 7200/11520 = 62.5% at cumulative 48, 192,
    # 768: volume x4, efficiency x2 each step, an exact square-root
    # curve (attendance stays inside the 25-operator roster).
    _entry(factory, "2026-03-23", 48, 8, defects=1)
    _entry(factory, "2026-03-24", 144, 12, defects=2)
    _entry(factory, "2026-03-25", 576, 24, defects=9)


def _forecast(factory: Cli, **fields: object) -> dict:
    stated: dict[str, object] = {"as_of": AS_OF, "mode": "forecast", "horizon_days": 7}
    stated.update(fields)
    return factory.ok("sewing-line efficiency-trend", **stated)


def test_learning_curve_forecast_matches_hand_oracle(factory: Cli) -> None:
    _learning(factory)
    payload = _forecast(factory)
    # Hand oracle: efficiency = 0.15625 * sqrt(cumulative / 48), so
    # the exponent is 0.5 and each doubling gains sqrt(2) - 1 =
    # 41.42%. Forecast attendance is the latest day's 24 operators,
    # capacity 24*480/12.5 = 921.6 pieces at 100%. Crediting each day
    # at the volume entering it: 576.00, 761.98, 953.82, 1149.71,
    # 1348.52, 1549.54, 1752.28 = 8091.85 pieces; day 3 starts at
    # 103.50%, the first day at or above the 85% target. Window
    # defects 12/768 carry forward: 8091.85 * 12/768 = 126.44,
    # leaving 7965.41 good.
    assert payload["verdict"] == "efficiency_forecast_ok"
    assert payload["mode"] == "forecast"
    assert payload["learning"] == 1
    assert payload["forecast_produced"] == "8091.85"
    (row,) = payload["rows"]
    assert row["line"] == "L-1"
    assert row["state"] == "learning"
    assert row["confidence"] == "low"
    assert row["usable_days"] == 3
    assert row["window_produced"] == 768
    assert row["window_dhu"] == "1.56"
    assert row["earned_minutes"] == "9600.00"
    assert row["attended_minutes"] == 21120
    assert row["window_efficiency_pct"] == "45.45"
    assert row["latest_efficiency_pct"] == "62.50"
    assert row["slope_pct_per_day"] == "23.4375"
    assert row["cumulative_produced"] == 768
    assert row["learning_exponent"] == "0.5000"
    assert row["gain_per_doubling_pct"] == "41.42"
    assert row["fit_r_squared"] == "1.0000"
    assert row["blended_smv_minutes"] == "12.5000"
    assert row["forecast_operators"] == 24
    assert row["forecast_days"] == 7
    assert row["forecast_produced"] == "8091.85"
    assert row["forecast_good_pieces"] == "7965.41"
    assert row["forecast_avg_daily"] == "1155.98"
    assert row["forecast_efficiency_pct"] == "125.43"
    assert row["forecast_end_efficiency_pct"] == "190.13"
    assert row["meets_target"] is True
    assert row["days_to_target"] == 3
    assert row["target_date"] == "2026-03-28"
    # The curve reaches 85% at 48 * (0.85/0.15625)^2 = 1420.49 pieces.
    assert row["extra_pieces_to_target"] == "652.49"
    # A forecast writes nothing: it repeats identically.
    assert _forecast(factory) == payload


def test_default_mode_is_the_trend_board_and_refuses_forecast_params(factory: Cli) -> None:
    _entry(factory, "2026-03-24", 100, 25)
    payload = factory.ok("sewing-line efficiency-trend", as_of=AS_OF, window_days=7)
    assert payload["verdict"] == "lines_steady"
    assert payload["rows"][0]["recent_produced"] == 100
    refused = factory.refused(
        "sewing-line efficiency-trend",
        as_of=AS_OF,
        horizon_days=7,
        expect=1,
        error="bad_requirement",
    )
    assert refused["details"]["parameters"] == ["horizon_days"]
    factory.refused(
        "sewing-line efficiency-trend", as_of=AS_OF, mode="guess", expect=1, error="bad_requirement"
    )


def test_declining_curve_never_reaches_target(factory: Cli) -> None:
    # The learning seed in reverse: 62.5%, 31.25%, 15.625%.
    _entry(factory, "2026-03-23", 576, 24)
    _entry(factory, "2026-03-24", 144, 12)
    _entry(factory, "2026-03-25", 48, 8)
    payload = factory.negative(
        "sewing-line efficiency-trend", as_of=AS_OF, mode="forecast", horizon_days=7
    )
    assert payload["verdict"] == "efficiency_declining"
    assert payload["declining"] == 1
    (row,) = payload["rows"]
    assert row["state"] == "declining"
    assert row["slope_pct_per_day"] == "-23.4375"
    assert row["learning_exponent"].startswith("-")
    assert row["meets_target"] is False
    assert row["days_to_target"] is None
    assert row["target_date"] is None
    assert row["extra_pieces_to_target"] is None


def test_plateau_below_target_and_second_line_without_data(factory: Cli) -> None:
    # 480 pieces at 25 operators is exactly 50% every day: exponent
    # zero, forecast 480 a day, never the 85% target.
    for day in ("2026-03-23", "2026-03-24", "2026-03-25"):
        _entry(factory, day, 480, 25)
    small_line(factory, "L-2", 10)
    payload = factory.negative(
        "sewing-line efficiency-trend", as_of=AS_OF, mode="forecast", horizon_days=7
    )
    assert payload["verdict"] == "efficiency_below_target"
    assert payload["lines"] == 2
    assert payload["plateau"] == 1
    assert payload["insufficient_data"] == 1
    assert payload["below_target"] == 1
    assert payload["forecast_produced"] == "3360.00"
    row, idle = payload["rows"]
    assert row["state"] == "plateau"
    assert row["learning_exponent"] == "0.0000"
    assert row["gain_per_doubling_pct"] == "0.00"
    assert row["fit_r_squared"] == "1.0000"
    assert row["forecast_end_efficiency_pct"] == "50.00"
    assert row["days_to_target"] is None
    assert idle["line"] == "L-2"
    assert idle["state"] == "insufficient_data"
    assert idle["forecast_produced"] is None


def test_insufficient_data_counts_excluded_and_prior_production(factory: Cli) -> None:
    # Before the 14-day window: volume learned on, not a fit point.
    _entry(factory, "2026-03-01", 100, 25)
    # Produced with nobody present: excluded, never credited.
    _entry(factory, "2026-03-25", 50, 0)
    payload = factory.negative("sewing-line efficiency-trend", as_of=AS_OF, mode="forecast")
    assert payload["verdict"] == "forecast_insufficient_data"
    (row,) = payload["rows"]
    assert row["state"] == "insufficient_data"
    assert row["confidence"] == "none"
    assert row["days_observed"] == 1
    assert row["usable_days"] == 0
    assert row["excluded_days"] == 1
    assert row["excluded_produced"] == 50
    assert row["cumulative_produced"] == 150
    assert row["window_efficiency_pct"] is None
    assert row["learning_exponent"] is None


def test_implausible_curve_stops_before_two_hundred_percent(factory: Cli) -> None:
    _learning(factory)
    payload = factory.negative(
        "sewing-line efficiency-trend", as_of=AS_OF, mode="forecast", horizon_days=14
    )
    # Day 8 of the oracle walk starts at 212.28%: the walk stops at
    # seven days instead of clamping the curve to a credible figure.
    assert payload["verdict"] == "forecast_implausible"
    assert payload["implausible"] == 1
    (row,) = payload["rows"]
    assert row["state"] == "implausible"
    assert row["forecast_days"] == 7
    assert row["forecast_produced"] == "8091.85"
    assert row["forecast_end_efficiency_pct"] == "190.13"
    assert row["days_to_target"] == 3


def test_forecast_parameters_are_range_checked(factory: Cli) -> None:
    for fields in (
        {"horizon_days": 0},
        {"horizon_days": 91},
        {"window_days": 2},
        {"window_days": 61},
        {"target_efficiency_pct": "0"},
        {"target_efficiency_pct": "201"},
    ):
        factory.refused(
            "sewing-line efficiency-trend",
            as_of=AS_OF,
            mode="forecast",
            expect=2,
            error="out_of_range",
            **fields,
        )
