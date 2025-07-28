"""Exact outcomes for buyer-economics calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

BUYER_ECON_CASES = (
    calc_table(
        "dynamic-discount-apr",
        ("discount_bp", "pay_days", "net_days"),
        [
            (
                ("200", "10", "60"),
                {"discount_pct": "2.00", "days_accelerated": 50, "apr_pct": "14.90"},
            ),
            (("300", "10", "30"), {"apr_pct": "56.44", "verdict": "take_discount"}),
        ],
    )
    + calc_table(
        "credit-insurance-cost",
        ("exposure_cents", "premium_bp", "expected_loss_bp", "deductible_bp"),
        [
            (
                ("1000000", "80", "150", "50"),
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
                ("1000000", "200", "100", None),
                {
                    "premium_cents": "20000",
                    "expected_recovery_cents": "10000",
                    "net_cost_cents": "10000",
                    "verdict": "premium_exceeds_expected_recovery",
                },
            ),
        ],
    )
    + calc_table(
        "fx-forward-points",
        ("spot_rate", "forward_rate", "tenor_days"),
        [
            (
                ("1.10", "1.1150", "90"),
                {
                    "forward_points": "150.00",
                    "annualised_premium_pct": "5.5303",
                    "direction": "premium",
                },
            ),
            (
                ("1.10", "1.09", "180"),
                {
                    "forward_points": "-100.00",
                    "annualised_premium_pct": "-1.8434",
                    "direction": "discount",
                },
            ),
            (
                ("1.10", "1.10", None),
                {"forward_points": "0.00", "annualised_premium_pct": "0.0000", "direction": "flat"},
            ),
        ],
    )
    + calc_table(
        "npv-machine",
        ("cost_cents", "annual_saving_cents", "years", "discount_bp", "salvage_cents"),
        [
            (
                ("500000", "150000", "5", "1000", "50000"),
                {
                    "pv_savings_cents": "568618",
                    "pv_salvage_cents": "31046",
                    "npv_cents": "99664",
                    "payback_years": "3.33",
                    "verdict": "invest",
                },
            ),
            (
                ("500000", "80000", "5", "0", None),
                {"pv_savings_cents": "400000", "npv_cents": "-100000", "verdict": "reject"},
            ),
        ],
    )
    + calc_table(
        "lease-vs-buy",
        (
            "price_cents",
            "lease_cents_per_year",
            "years",
            "discount_bp",
            "maintenance_cents_per_year",
            "salvage_cents",
        ),
        [
            (
                ("500000", "130000", "5", "1000", "10000", "50000"),
                {
                    "pv_lease_cents": "492802",
                    "pv_buy_cents": "506862",
                    "saving_cents": "14060",
                    "cheaper": "lease",
                },
            ),
            (
                ("300000", "130000", "5", "0", None, None),
                {"pv_lease_cents": "650000", "pv_buy_cents": "300000", "cheaper": "buy"},
            ),
        ],
    )
    + calc_table(
        "concentration-hhi",
        ("share_a_bp", "share_b_bp", "share_c_bp"),
        [
            (("5000", "3000", "1000"), {"hhi": "3500", "residual_share_bp": 1000, "band": "high"}),
            (
                ("2000", "1500", "1000"),
                {"hhi": "725", "residual_share_bp": 5500, "band": "unconcentrated"},
            ),
            (
                ("4000", "2000", None),
                {"hhi": "2000", "residual_share_bp": 4000, "band": "moderate"},
            ),
        ],
    )
)


@calc_cases(BUYER_ECON_CASES, "finance")
def test_buyer_econ_calculator_exact_outcomes() -> None:
    pass


BUYER_ECON_REFUSALS = [
    ("dynamic-discount-apr", {"discount_bp": "0"}, "zero_discount"),
    (
        "dynamic-discount-apr",
        {"discount_bp": "200", "pay_days": "60", "net_days": "60"},
        "bad_terms",
    ),
    ("concentration-hhi", {"share_a_bp": "6000", "share_b_bp": "5000"}, "share_over_100"),
    ("npv-machine", {"cost_cents": "0", "annual_saving_cents": "10", "years": "5"}),
]


@calc_refusals(BUYER_ECON_REFUSALS)
def test_buyer_econ_calculator_refusals() -> None:
    pass
