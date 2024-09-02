"""Exact outcomes for buyer-economics calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "dynamic-discount-apr",
        {"discount_bp": "200", "pay_days": "10", "net_days": "60"},
        # Classic 2/10 net 60: 2/98 * 365/50 = 14.90 percent a year.
        {"discount_pct": "2.00", "days_accelerated": 50, "apr_pct": "14.90"},
    ),
    (
        "dynamic-discount-apr",
        {"discount_bp": "300", "pay_days": "10", "net_days": "30"},
        {"apr_pct": "56.44", "verdict": "take_discount"},
    ),
    (
        "credit-insurance-cost",
        {
            "exposure_cents": "1000000",
            "premium_bp": "80",
            "expected_loss_bp": "150",
            "deductible_bp": "50",
        },
        {
            "premium_cents": "8000",
            "expected_loss_cents": "15000",
            "deductible_cents": "5000",
            "expected_recovery_cents": "10000",
            "net_cost_cents": "-2000",
            "verdict": "worth_it",
        },
    ),
    (
        "credit-insurance-cost",
        {"exposure_cents": "1000000", "premium_bp": "200", "expected_loss_bp": "100"},
        {
            "premium_cents": "20000",
            "expected_recovery_cents": "10000",
            "net_cost_cents": "10000",
            "verdict": "premium_exceeds_expected_recovery",
        },
    ),
    (
        "fx-forward-points",
        {"spot_rate": "1.10", "forward_rate": "1.1150", "tenor_days": "90"},
        {"forward_points": "150.00", "annualised_premium_pct": "5.5303", "direction": "premium"},
    ),
    (
        "fx-forward-points",
        {"spot_rate": "1.10", "forward_rate": "1.09", "tenor_days": "180"},
        {"forward_points": "-100.00", "annualised_premium_pct": "-1.8434", "direction": "discount"},
    ),
    (
        "fx-forward-points",
        {"spot_rate": "1.10", "forward_rate": "1.10"},
        {"forward_points": "0.00", "annualised_premium_pct": "0.0000", "direction": "flat"},
    ),
    (
        "npv-machine",
        {
            "cost_cents": "500000",
            "annual_saving_cents": "150000",
            "years": "5",
            "discount_bp": "1000",
            "salvage_cents": "50000",
        },
        # Annuity factor 5y at 10% is 3.79079; salvage discounted
        # by 1.1^5. NPV = 568618 + 31046 - 500000.
        {
            "pv_savings_cents": "568618",
            "pv_salvage_cents": "31046",
            "npv_cents": "99664",
            "payback_years": "3.33",
            "verdict": "invest",
        },
    ),
    (
        "npv-machine",
        {"cost_cents": "500000", "annual_saving_cents": "80000", "years": "5", "discount_bp": "0"},
        {"pv_savings_cents": "400000", "npv_cents": "-100000", "verdict": "reject"},
    ),
    (
        "lease-vs-buy",
        {
            "price_cents": "500000",
            "lease_cents_per_year": "130000",
            "years": "5",
            "discount_bp": "1000",
            "maintenance_cents_per_year": "10000",
            "salvage_cents": "50000",
        },
        {
            "pv_lease_cents": "492802",
            "pv_buy_cents": "506862",
            "saving_cents": "14060",
            "cheaper": "lease",
        },
    ),
    (
        "lease-vs-buy",
        {
            "price_cents": "300000",
            "lease_cents_per_year": "130000",
            "years": "5",
            "discount_bp": "0",
        },
        {"pv_lease_cents": "650000", "pv_buy_cents": "300000", "cheaper": "buy"},
    ),
    (
        "concentration-hhi",
        {"share_a_bp": "5000", "share_b_bp": "3000", "share_c_bp": "1000"},
        # 50^2 + 30^2 + 10^2 = 3500, highly concentrated.
        {"hhi": "3500", "residual_share_bp": 1000, "band": "high"},
    ),
    (
        "concentration-hhi",
        {"share_a_bp": "2000", "share_b_bp": "1500", "share_c_bp": "1000"},
        {"hhi": "725", "residual_share_bp": 5500, "band": "unconcentrated"},
    ),
    (
        "concentration-hhi",
        {"share_a_bp": "4000", "share_b_bp": "2000"},
        {"hhi": "2000", "residual_share_bp": 4000, "band": "moderate"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_buyer_econ_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "finance"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    ("dynamic-discount-apr", {"discount_bp": "0"}, "zero_discount"),
    (
        "dynamic-discount-apr",
        {"discount_bp": "200", "pay_days": "60", "net_days": "60"},
        "bad_terms",
    ),
    ("concentration-hhi", {"share_a_bp": "6000", "share_b_bp": "5000"}, "share_over_100"),
    ("npv-machine", {"cost_cents": "0", "annual_saving_cents": "10", "years": "5"}, "out_of_range"),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_buyer_econ_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2
