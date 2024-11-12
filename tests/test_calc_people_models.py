"""Exact outcomes for people-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_multi_skill_flexibility_fragile_coverage() -> None:
    params = {"operators_per_operation": "3,1,2,1,4,2", "operations": "6"}
    result = run_calc("multi-skill-flexibility", params)
    assert str(result["mean_coverage_depth"]) == "2.1667"
    assert result["single_covered"] == 2
    assert str(result["single_covered_pct"]) == "33.33"
    assert result["verdict"] == "fragile"
    uncovered = run_calc(
        "multi-skill-flexibility", {"operators_per_operation": "2,0,3", "operations": "3"}
    )
    assert uncovered["verdict"] == "uncovered_present"
    mismatch = {"operators_per_operation": "2,3", "operations": "3"}
    assert_calc_refusal("multi-skill-flexibility", mismatch, "length_mismatch")


def test_wage_per_earned_minute_efficiency_tax() -> None:
    # 30,000c over 12,480 attended minutes at 75% efficiency.
    params = {"monthly_wage_cents": "30000", "attended_minutes": "12480", "efficiency_bp": "7500"}
    result = run_calc("wage-per-earned-minute", params)
    assert str(result["attended_rate_cents"]) == "2.4038"
    assert str(result["earned_rate_cents"]) == "3.2051"
    assert str(result["efficiency_tax_pct"]) == "33.33"
    assert result["verdict"] == "efficiency_ok"
    low = run_calc("wage-per-earned-minute", {**params, "efficiency_bp": "5000"})
    assert low["verdict"] == "efficiency_costly"
    assert_calc_refusal("wage-per-earned-minute", {**params, "efficiency_bp": "0"}, "out_of_range")


def test_operator_churn_cost_cash_and_lost_pieces() -> None:
    params = {
        "operators": "200",
        "leavers_per_year": "60",
        "replacement_cost_cents": "15000",
        "training_days": "20",
        "daily_output": "40",
    }
    result = run_calc("operator-churn-cost", params)
    assert str(result["churn_pct"]) == "30.00"
    assert result["replacement_cash_cents"] == 900000
    assert str(result["lost_pieces_training"]) == "24000.00"
    assert result["cost_per_operator_cents"] == 4500
    assert result["verdict"] == "churn_high"
    managed = run_calc("operator-churn-cost", {**params, "leavers_per_year": "20"})
    assert managed["verdict"] == "churn_managed"


def test_supervision_span_wide_and_ok() -> None:
    wide = run_calc("supervision-span", {"operators": "240", "supervisors": "6", "lines": "8"})
    assert str(wide["operators_per_supervisor"]) == "40.00"
    assert str(wide["supervisors_per_line"]) == "0.7500"
    assert wide["verdict"] == "span_wide"
    ok = run_calc("supervision-span", {"operators": "200", "supervisors": "8", "lines": "8"})
    assert str(ok["operators_per_supervisor"]) == "25.00"
    assert ok["verdict"] == "span_ok"
