"""Supplier scorecard forecast mode: trend oracle and verdicts."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from tests.conftest import Cli, fabric_roll, inspect_roll_ok

SERIES = {
    "delivery_days": "10,11,12,13",
    "quality_pct": "2,3,5,6",
    "price_cents": "1000,1020,1010,1050",
}
WEIGHTS = {
    "delivery_days": Fraction(35, 100),
    "quality_pct": Fraction(40, 100),
    "price_cents": Fraction(25, 100),
}


def oracle(values: list[int], horizon: int = 3) -> dict[str, object]:
    """Independent least-squares recomputation in exact rationals."""
    n = len(values)
    x_mean = Fraction(n - 1, 2)
    mean = Fraction(sum(values), n)
    sxx = sum((Fraction(i) - x_mean) ** 2 for i in range(n))
    sxy = sum((Fraction(i) - x_mean) * (value - mean) for i, value in enumerate(values))
    slope = sxy / sxx
    intercept = mean - slope * x_mean
    residuals = [value - (intercept + slope * i) for i, value in enumerate(values)]
    ss_res = sum(residual**2 for residual in residuals)
    ss_tot = sum((value - mean) ** 2 for value in values)
    forecasts = [intercept + slope * (n - 1 + offset) for offset in range(1, horizon + 1)]
    return {
        "mean": mean,
        "slope": slope,
        "intercept": intercept,
        "r_squared": 1 - ss_res / ss_tot if ss_tot else Fraction(1),
        "max_abs_residual": max(abs(residual) for residual in residuals),
        "forecasts": forecasts,
        "change_vs_last_pct": (forecasts[-1] - values[-1]) * 100 / values[-1],
    }


def q(value: Fraction, places: str) -> str:
    decimal = Decimal(value.numerator) / Decimal(value.denominator)
    return str(decimal.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def seed(factory: Cli, supplier: str = "Acme Textiles") -> None:
    fabric_roll(factory, "R-A1", supplier=supplier)
    inspect_roll_ok(factory, code="R-A1")


def forecast(factory: Cli, **overrides: object) -> dict:
    fields: dict[str, object] = {"supplier": "Acme Textiles", "mode": "forecast", **SERIES}
    fields.update(overrides)
    return factory.negative("fabric supplier-scorecard", **fields)


def test_forecast_matches_fraction_oracle(factory: Cli) -> None:
    seed(factory)
    result = forecast(factory)
    assert result["verdict"] == "supplier_risk"
    assert result["forecast_verdict"] == "supplier_risk"
    assert result["baseline_verdict"] == "reliable"
    assert result["baseline"]["rolls"] == 1
    assert result["periods"] == 4
    assert result["horizon_periods"] == 3
    assert result["risk_dimensions"] == ["delivery_days", "quality_pct"]
    assert result["watch_dimensions"] == ["price_cents"]

    composite = Fraction(0)
    rows = {row["dimension"]: row for row in result["rows"]}
    for field, text in SERIES.items():
        expected = oracle([int(part) for part in text.split(",")])
        composite += WEIGHTS[field] * expected["change_vs_last_pct"]  # type: ignore[operator]
        row = rows[field]
        assert row["mean"] == q(expected["mean"], "0.0001")  # type: ignore[arg-type]
        assert row["slope_per_period"] == q(expected["slope"], "0.0001")  # type: ignore[arg-type]
        assert row["intercept"] == q(expected["intercept"], "0.0001")  # type: ignore[arg-type]
        assert row["r_squared"] == q(expected["r_squared"], "0.0001")  # type: ignore[arg-type]
        assert row["max_abs_residual"] == q(expected["max_abs_residual"], "0.0001")  # type: ignore[arg-type]
        assert [entry["forecast"] for entry in row["forecasts"]] == [
            q(point, "0.0001")
            for point in expected["forecasts"]  # type: ignore[union-attr]
        ]
        assert row["change_vs_last_pct"] == q(expected["change_vs_last_pct"], "0.01")  # type: ignore[arg-type]
        assert row["direction"] == "adverse"
    assert result["composite_change_pct"] == q(composite, "0.01") == "37.53"

    # Perfect delivery fit: zero-width interval; noisy price fit widens.
    delivery = rows["delivery_days"]["forecasts"]
    assert all(entry["lower_95"] == entry["forecast"] == entry["upper_95"] for entry in delivery)
    price = rows["price_cents"]["forecasts"]
    assert Decimal(price[-1]["lower_95"]) < Decimal(price[-1]["forecast"])
    assert Decimal(price[-1]["upper_95"]) > Decimal(price[-1]["forecast"])
    widths = [Decimal(e["upper_95"]) - Decimal(e["lower_95"]) for e in price]
    assert widths == sorted(widths)
    assert rows["delivery_days"]["periods_to_10pct_worse"] == 2
    assert rows["quality_pct"]["periods_to_10pct_worse"] == 1
    assert rows["price_cents"]["periods_to_10pct_worse"] == 9


def test_forecast_improving_and_watch(factory: Cli) -> None:
    seed(factory)
    improving = factory.ok(
        "fabric supplier-scorecard",
        supplier="Acme Textiles",
        mode="forecast",
        delivery_days="13,12,11,10",
        quality_pct="6,5.5,5,4.5",
        price_cents="1050,1010,1020,1000",
    )
    assert improving["verdict"] == "improving"
    assert Decimal(improving["composite_change_pct"]) < 0
    assert all(row["periods_to_10pct_worse"] is None for row in improving["rows"])

    watch = factory.ok(
        "fabric supplier-scorecard",
        supplier="Acme Textiles",
        mode="forecast",
        delivery_days="10,10,10,10",
        quality_pct="4,4,4,4",
        price_cents="1000,1005,1010,1015",
        horizon_periods=1,
    )
    assert watch["verdict"] == "supplier_watch"
    assert watch["watch_dimensions"] == ["price_cents"]
    rows = {row["dimension"]: row for row in watch["rows"]}
    assert rows["delivery_days"]["direction"] == "flat"
    assert rows["delivery_days"]["r_squared"] == "1.0000"
    assert rows["price_cents"]["forecast_end"] == "1020.0000"


def test_forecast_below_zero_quality_is_risk(factory: Cli) -> None:
    seed(factory)
    result = factory.negative(
        "fabric supplier-scorecard",
        supplier="Acme Textiles",
        mode="forecast",
        delivery_days="10,10,10",
        quality_pct="2,1,0",
        price_cents="1000,1000,1000",
    )
    # Slope is improving, so the forecast end is negative: flagged
    # out of range rather than clamped to a clean zero.
    quality = next(row for row in result["rows"] if row["dimension"] == "quality_pct")
    assert quality["change_vs_last_pct"] is None
    assert quality["out_of_range_forecast"] is True
    assert result["verdict"] == "supplier_risk"


def test_scorecard_mode_unchanged_and_inputs_refused(factory: Cli) -> None:
    seed(factory)
    plain = factory.ok("fabric supplier-scorecard", supplier="Acme Textiles")
    assert plain["verdict"] == "reliable"
    assert "rows" not in plain and "mode" not in plain
    factory.refused(
        "fabric supplier-scorecard",
        supplier="Acme Textiles",
        delivery_days="10,11,12",
        expect=2,
        error="forecast_requires_mode",
    )
    factory.refused(
        "fabric supplier-scorecard",
        supplier="Acme Textiles",
        mode="guess",
        expect=2,
        error="bad_choice",
    )


def test_forecast_refusals(factory: Cli) -> None:
    seed(factory)
    base: dict[str, object] = {"supplier": "Acme Textiles", "mode": "forecast", **SERIES}
    cases = [
        ({"quality_pct": ""}, "missing_series"),
        ({"delivery_days": "10,11"}, "out_of_range"),
        ({"price_cents": "1000,1020,1010"}, "series_length_mismatch"),
        ({"quality_pct": "2,3,5,101"}, "out_of_range"),
        ({"delivery_days": "10,0,12,13"}, "out_of_range"),
        ({"delivery_days": "10,,12,13"}, "bad_series"),
        ({"horizon_periods": 13}, "out_of_range"),
        ({"horizon_periods": 0}, "out_of_range"),
    ]
    for override, error in cases:
        factory.refused("fabric supplier-scorecard", expect=2, error=error, **{**base, **override})
    factory.refused(
        "fabric supplier-scorecard",
        supplier="Ghost Ltd",
        mode="forecast",
        expect=1,
        error="unknown_supplier",
        **SERIES,
    )
    # Refusals and forecasts write nothing: the record is untouched.
    assert factory.ok("fabric supplier-scorecard", supplier="Acme Textiles")["rolls"] == 1
