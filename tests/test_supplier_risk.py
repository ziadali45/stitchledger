"""Supplier scorecard forecast mode: trend oracle and verdicts."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

import pytest

from tests.conftest import Cli, fabric_roll, inspect_roll_ok, outcome_run, trend_oracle
from tests.conftest import half_up_fraction as q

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


def trend_oracle_h3(values: list[int]) -> dict[str, object]:
    return trend_oracle(values, 3)


def seed(factory: Cli, supplier: str = "Acme Textiles") -> None:
    fabric_roll(factory, "R-A1", supplier=supplier)
    inspect_roll_ok(factory, code="R-A1")


def scorecard(factory: Cli, outcome: str = "ok", **fields: object) -> dict:
    """One supplier-scorecard call for Acme Textiles unless restated."""
    terms: dict[str, object] = {"supplier": "Acme Textiles"}
    terms.update(fields)
    return outcome_run(factory, outcome)("fabric supplier-scorecard", **terms)


def forecast(factory: Cli, **overrides: object) -> dict:
    fields: dict[str, object] = {"mode": "forecast", **SERIES}
    fields.update(overrides)
    return scorecard(factory, "negative", **fields)


@pytest.fixture()
def seeded_factory(factory: Cli) -> Cli:
    """Seeded factory with one inspected Acme Textiles roll."""
    seed(factory)
    return factory


def test_forecast_matches_fraction_oracle(seeded_factory: Cli) -> None:
    factory = seeded_factory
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
        expected = trend_oracle_h3([int(part) for part in text.split(",")])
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


def test_forecast_improving_and_watch(seeded_factory: Cli) -> None:
    factory = seeded_factory
    improving = scorecard(
        factory,
        mode="forecast",
        delivery_days="13,12,11,10",
        quality_pct="6,5.5,5,4.5",
        price_cents="1050,1010,1020,1000",
    )
    assert improving["verdict"] == "improving"
    assert Decimal(improving["composite_change_pct"]) < 0
    assert all(row["periods_to_10pct_worse"] is None for row in improving["rows"])

    watch = scorecard(
        factory,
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


def test_forecast_below_zero_quality_is_risk(seeded_factory: Cli) -> None:
    factory = seeded_factory
    result = scorecard(
        factory,
        "negative",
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


def test_scorecard_mode_unchanged_and_inputs_refused(seeded_factory: Cli) -> None:
    factory = seeded_factory
    plain = scorecard(factory)
    assert plain["verdict"] == "reliable"
    assert "rows" not in plain and "mode" not in plain
    scorecard(
        factory, "refused", delivery_days="10,11,12", expect=2, error="forecast_requires_mode"
    )
    scorecard(factory, "refused", mode="guess", expect=2, error="bad_choice")


def test_forecast_refusals(seeded_factory: Cli) -> None:
    factory = seeded_factory
    base: dict[str, object] = {"mode": "forecast", **SERIES}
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
        scorecard(factory, "refused", expect=2, error=error, **{**base, **override})
    scorecard(
        factory,
        "refused",
        supplier="Ghost Ltd",
        mode="forecast",
        expect=1,
        error="unknown_supplier",
        **SERIES,
    )
    # Refusals and forecasts write nothing: the record is untouched.
    assert scorecard(factory)["rolls"] == 1
