"""Defect Pareto forecast mode: bucket oracle, DHU projection, verdicts."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from tests.conftest import Cli, close, open_final, produce, second_order

ENDS = ("2026-03-08", "2026-03-15", "2026-03-22", "2026-03-29")
SERIES = {
    "open-seam": ("stitching", [10, 12, 14, 16]),
    "stain": ("fabric", [20, 16, 12, 8]),
    "broken-stitch": ("stitching", [2, 4, 6, 8]),
}
FORECAST = {
    "mode": "forecast",
    "as_of": "2026-03-29",
    "bucket_days": 7,
    "buckets": 4,
    "horizon_buckets": 2,
}


def oracle(values: list[int], horizon: int = 2) -> dict[str, object]:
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
    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": 1 - ss_res / ss_tot if ss_tot else Fraction(1),
        "max_abs_residual": max(abs(residual) for residual in residuals),
        "forecasts": [intercept + slope * (n - 1 + offset) for offset in range(1, horizon + 1)],
    }


def q(value: Fraction, places: str = "0.0001") -> str:
    decimal = Decimal(value.numerator) / Decimal(value.denominator)
    return str(decimal.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def seed_buckets(
    factory: Cli, series: dict[str, tuple[str, list[int]]], *, prefix: str = "INS"
) -> None:
    for index, day in enumerate(ENDS):
        code = f"{prefix}-{index}"
        open_final(factory, code)
        close(factory, code, 0, date=day)
        for defect_code, (category, counts) in series.items():
            factory.defect_record(
                inspection_id=code,
                defect_code=defect_code,
                category=category,
                count=counts[index],
                severity="critical" if defect_code == "open-seam" and index == 3 else "major",
            )


def test_forecast_matches_oracle_and_dhu_limit(factory: Cli) -> None:
    seed_buckets(factory, SERIES)
    # Outside the window on both sides: neither may enter a bucket.
    for code, day in (("INS-EARLY", "2026-03-01"), ("INS-LATE", "2026-03-30")):
        open_final(factory, code)
        close(factory, code, 0, date=day)
        factory.defect_record(
            inspection_id=code, defect_code="stain", category="fabric", count=70, severity="major"
        )
    for day, defects in zip(ENDS, (20, 30, 40, 50), strict=True):
        produce(factory, 1000, entry_date=day, defects=defects)
    # Another PO's defects and production stay out of a scoped forecast.
    second_order(factory)
    factory.inspection("INS-OTHER", po_id="PO-2", kind="final", lot_size=1000)
    close(factory, "INS-OTHER", 0, date="2026-03-29")
    factory.defect_record(
        inspection_id="INS-OTHER",
        defect_code="stain",
        category="fabric",
        count=70,
        severity="major",
    )
    factory.production_entry(
        po_id="PO-2",
        entry_date="2026-03-29",
        hour=10,
        produced=10,
        defects=10,
        operators_present=25,
    )

    result = factory.negative("defect pareto", po="PO-1", dhu_limit="6.5", **FORECAST)
    assert result["verdict"] == "defect_risk"
    assert result["reasons"] == [
        "dhu_forecast_over_limit",
        "dhu_rising",
        "forecast_concentration",
        "vital_few_share_gaining",
    ]
    assert result["bucket_ends"] == list(ENDS)
    assert result["window_start_exclusive"] == "2026-03-01"
    assert result["observed_counts"] == [32, 32, 32, 32]
    assert result["total_defects_observed"] == 128
    assert result["forecast_total_defects"] == "64.0000"
    assert result["vital_few_observed"] == ["stain", "open-seam"]
    assert result["vital_few_forecast"] == ["open-seam", "broken-stitch"]
    assert result["rising_codes"] == ["open-seam", "broken-stitch"]

    rows = {row["defect_code"]: row for row in result["rows"]}
    for code, (_, counts) in SERIES.items():
        expected = oracle(counts)
        row = rows[code]
        assert row["observed_counts"] == counts
        assert row["slope_per_bucket"] == q(expected["slope"])  # type: ignore[arg-type]
        assert row["intercept"] == q(expected["intercept"])  # type: ignore[arg-type]
        assert row["r_squared"] == q(expected["r_squared"])  # type: ignore[arg-type]
        assert [entry["forecast"] for entry in row["forecasts"]] == [
            q(point)
            for point in expected["forecasts"]  # type: ignore[union-attr]
        ]
        # Perfect fits: the prediction interval collapses to the point.
        assert all(
            entry["lower_95"] == entry["forecast"] == entry["upper_95"]
            for entry in row["forecasts"]
        )
    assert rows["open-seam"]["rank"] == 2
    assert rows["open-seam"]["forecast_rank"] == 1
    assert rows["open-seam"]["share_pct"] == "40.63"
    assert rows["open-seam"]["forecast_share_pct"] == "59.38"
    assert rows["open-seam"]["share_change_pp"] == "18.75"
    assert rows["open-seam"]["critical"] == 16
    assert rows["stain"]["direction"] == "falling"

    dhu = result["dhu"]
    expected_dhu = oracle([2, 3, 4, 5])
    assert [bucket["dhu"] for bucket in dhu["buckets"]] == ["2.0000", "3.0000", "4.0000", "5.0000"]
    assert dhu["trend"]["slope_per_bucket"] == q(expected_dhu["slope"])  # type: ignore[arg-type]
    assert [entry["forecast_dhu"] for entry in dhu["forecasts"]] == ["6.0000", "7.0000"]
    assert [entry["bucket_end"] for entry in dhu["forecasts"]] == ["2026-04-05", "2026-04-12"]
    assert [entry["expected_defects_at_mean_produced"] for entry in dhu["forecasts"]] == [
        "60.0000",
        "70.0000",
    ]
    assert dhu["change_vs_last_pct"] == "40.00"
    assert dhu["already_over_limit"] is False
    assert dhu["buckets_to_limit"] == 2

    unscoped = factory.negative("defect pareto", **FORECAST)
    assert unscoped["total_defects_observed"] == 198


def test_improving_negative_forecasts_and_dhu_gap(factory: Cli) -> None:
    seed_buckets(
        factory,
        {
            "open-seam": ("stitching", [16, 12, 8, 4]),
            "stain": ("fabric", [12, 9, 6, 3]),
            "broken-stitch": ("stitching", [8, 6, 4, 2]),
        },
    )
    # No production in bucket 1: the DHU reading is absent, not zero,
    # and the fit keeps buckets 0, 2, 3 at their true distance.
    for day, defects in (("2026-03-08", 50), ("2026-03-22", 30), ("2026-03-29", 20)):
        produce(factory, 1000, entry_date=day, defects=defects)
    result = factory.ok("defect pareto", po="PO-1", **FORECAST)
    assert result["verdict"] == "improving"
    assert result["negative_forecast_codes"] == ["open-seam", "stain", "broken-stitch"]
    assert Decimal(result["forecast_total_defects"]) < 0
    assert result["vital_few_forecast"] == []
    assert all(row["forecast_share_pct"] is None for row in result["rows"])
    dhu = result["dhu"]
    assert dhu["observed_buckets"] == 3
    assert dhu["buckets"][1]["dhu"] is None
    assert dhu["trend"]["direction"] == "falling"
    assert Decimal(dhu["forecast_end"]) < Decimal(dhu["last_dhu"])


def test_pareto_mode_unchanged_and_inputs_refused(factory: Cli) -> None:
    seed_buckets(factory, SERIES)
    plain = factory.ok("defect pareto", po="PO-1")
    assert plain["total_defects"] == 128
    assert "verdict" not in plain and "mode" not in plain
    assert plain["rows"][0]["defect_code"] == "stain"
    factory.refused("defect pareto", po="PO-1", buckets=4, expect=2, error="forecast_requires_mode")
    factory.refused(
        "defect pareto", po="PO-1", dhu_limit="5", expect=2, error="forecast_requires_mode"
    )
    factory.refused("defect pareto", po="PO-1", mode="guess", expect=2, error="bad_choice")


def test_no_data_and_forecast_refusals(factory: Cli) -> None:
    empty = factory.ok("defect pareto", **FORECAST)
    assert empty["verdict"] == "no_data"
    assert empty["rows"] == []
    assert empty["dhu"]["state"] == "insufficient_history"
    assert empty["dhu"]["forecasts"] == []
    cases = [
        ({"buckets": 2}, "out_of_range"),
        ({"buckets": 27}, "out_of_range"),
        ({"bucket_days": 0}, "out_of_range"),
        ({"bucket_days": 32}, "out_of_range"),
        ({"horizon_buckets": 0}, "out_of_range"),
        ({"horizon_buckets": 13}, "out_of_range"),
        ({"dhu_limit": "-1"}, "out_of_range"),
        ({"dhu_limit": "1001"}, "out_of_range"),
        ({"dhu_limit": "soon"}, "bad_decimal"),
        ({"as_of": "29-03-2026"}, "bad_date"),
    ]
    for override, error in cases:
        factory.refused("defect pareto", expect=2, error=error, **{**FORECAST, **override})
    # Refusals and forecasts write nothing.
    assert factory.ok("defect pareto")["total_defects"] == 0
