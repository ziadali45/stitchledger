"""Exact outcomes for outsourcing calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        # Vendor per accepted: 80 + (5 transport + 10% x 20 handling) / 90%
        # = 87.78c. Margin over 70c in-house variable is 17.78c, so the
        # 100,000c setup breaks even at 5,625 pieces.
        "make-or-buy-volume",
        {
            "fixed_setup_cents": "100000",
            "inhouse_variable_cents_per_piece": "70",
            "vendor_rate_cents_per_piece": "80",
            "transport_cents_per_piece": "5",
            "reject_bp": "1000",
            "handling_cents_per_reject": "20",
            "planned_pieces": "10000",
        },
        {
            "vendor_cents_per_accepted": "87.78",
            "margin_cents_per_piece": "17.78",
            "breakeven_pieces": 5625,
            "inhouse_total_cents": 800000,
            "vendor_total_cents": "877778",
            "saving_cents": "77778",
            "verdict": "inhouse_cheaper",
        },
    ),
    (
        "make-or-buy-volume",
        {
            "fixed_setup_cents": "10000",
            "inhouse_variable_cents_per_piece": "90",
            "vendor_rate_cents_per_piece": "80",
            "planned_pieces": "1000",
        },
        {
            "vendor_cents_per_accepted": "80.00",
            "margin_cents_per_piece": "-10.00",
            "breakeven_pieces": None,
            "inhouse_total_cents": 100000,
            "vendor_total_cents": "80000",
            "verdict": "vendor_cheaper",
        },
    ),
    (
        "make-or-buy-volume",
        {
            "fixed_setup_cents": "0",
            "inhouse_variable_cents_per_piece": "80",
            "vendor_rate_cents_per_piece": "80",
            "planned_pieces": "100",
        },
        {"breakeven_pieces": None, "saving_cents": "0", "verdict": "equal_cost"},
    ),
    (
        # 20,000 reserved at 10c = 200,000c; 75% used avoids
        # 15,000 x 20c spot premium = 300,000c.
        "capacity-reservation-cost",
        {
            "reserved_pieces_per_day": "1000",
            "days": "20",
            "reservation_fee_cents_per_piece": "10",
            "utilisation_bp": "7500",
            "spot_premium_cents_per_piece": "20",
        },
        {
            "reserved_pieces": 20000,
            "used_pieces": "15000",
            "idle_pieces": "5000",
            "reservation_cost_cents": 200000,
            "spot_premium_cost_cents": "300000",
            "saving_cents": "100000",
            "effective_fee_cents_per_used_piece": "13.33",
            "breakeven_utilisation_pct": "50.00",
            "verdict": "reservation_pays",
        },
    ),
    (
        "capacity-reservation-cost",
        {
            "reserved_pieces_per_day": "1000",
            "days": "20",
            "reservation_fee_cents_per_piece": "10",
            "utilisation_bp": "2500",
            "spot_premium_cents_per_piece": "20",
        },
        {"used_pieces": "5000", "saving_cents": "-100000", "verdict": "spot_cheaper"},
    ),
    (
        "capacity-reservation-cost",
        {
            "reserved_pieces_per_day": "1000",
            "days": "20",
            "reservation_fee_cents_per_piece": "10",
            "utilisation_bp": "5000",
            "spot_premium_cents_per_piece": "20",
        },
        {
            "saving_cents": "0",
            "effective_fee_cents_per_used_piece": "20.00",
            "verdict": "break_even",
        },
    ),
    (
        # Base 5,000 x 80c = 400,000c; 25% premium = 100,000c against
        # five days at 30,000c penalty avoided.
        "expedite-premium",
        {
            "pieces": "5000",
            "base_rate_cents_per_piece": "80",
            "premium_bp": "2500",
            "days_saved": "5",
            "late_penalty_cents_per_day": "30000",
        },
        {
            "base_cost_cents": 400000,
            "premium_cents": "100000",
            "penalty_avoided_cents": 150000,
            "net_benefit_cents": "50000",
            "premium_cents_per_day_saved": "20000",
            "verdict": "expedite",
        },
    ),
    (
        "expedite-premium",
        {
            "pieces": "5000",
            "base_rate_cents_per_piece": "80",
            "premium_bp": "5000",
            "days_saved": "5",
            "late_penalty_cents_per_day": "30000",
        },
        {"premium_cents": "200000", "net_benefit_cents": "-50000", "verdict": "not_worth_it"},
    ),
    (
        "expedite-premium",
        {
            "pieces": "5000",
            "base_rate_cents_per_piece": "80",
            "premium_bp": "2500",
            "days_saved": "5",
            "late_penalty_cents_per_day": "10000",
            "avoided_chargeback_cents": "60000",
        },
        {"benefit_cents": "110000", "net_benefit_cents": "10000", "verdict": "expedite"},
    ),
    (
        # 50 rejects x 600c value = 30,000c lost; 50% chargeback is
        # 15,000c uncapped, capped at 10,000c.
        "reject-chargeback",
        {
            "rejected_pieces": "50",
            "garment_value_cents_per_piece": "600",
            "vendor_rate_cents_per_piece": "80",
            "chargeback_bp": "5000",
            "cap_cents": "10000",
        },
        {
            "gross_value_loss_cents": 30000,
            "chargeback_cents_per_piece": "300.00",
            "uncapped_chargeback_cents": "15000",
            "recoverable_cents": "10000",
            "cap_applied": True,
            "net_value_loss_cents": "20000",
            "unpaid_vendor_rate_cents": 4000,
            "verdict": "capped",
        },
    ),
    (
        "reject-chargeback",
        {
            "rejected_pieces": "50",
            "garment_value_cents_per_piece": "600",
            "vendor_rate_cents_per_piece": "80",
            "chargeback_bp": "5000",
        },
        {
            "recoverable_cents": "15000",
            "cap_applied": False,
            "net_value_loss_cents": "15000",
            "verdict": "recoverable",
        },
    ),
    (
        "reject-chargeback",
        {
            "rejected_pieces": "50",
            "garment_value_cents_per_piece": "600",
            "vendor_rate_cents_per_piece": "80",
            "chargeback_bp": "0",
        },
        {"recoverable_cents": "0", "net_value_loss_cents": "30000", "verdict": "no_chargeback"},
    ),
    (
        # Retained 100,000c at 12% for 60 days costs 1,973c, 0.20% of
        # the 1,000,000c payable.
        "retention-financing-cost",
        {
            "payable_cents": "1000000",
            "retention_bp": "1000",
            "retention_days": "60",
            "annual_rate_bp": "1200",
        },
        {
            "retained_cents": "100000",
            "released_now_cents": "900000",
            "financing_cost_cents": "1973",
            "effective_cost_pct_of_payable": "0.20",
            "verdict": "retention_cheap",
        },
    ),
    (
        "retention-financing-cost",
        {
            "payable_cents": "1000000",
            "retention_bp": "5000",
            "retention_days": "180",
            "annual_rate_bp": "2000",
        },
        {
            "retained_cents": "500000",
            "financing_cost_cents": "49315",
            "effective_cost_pct_of_payable": "4.93",
            "verdict": "retention_costly",
        },
    ),
    (
        "retention-financing-cost",
        {
            "payable_cents": "1000000",
            "retention_bp": "0",
            "retention_days": "60",
            "annual_rate_bp": "1200",
        },
        {"retained_cents": "0", "financing_cost_cents": "0", "verdict": "no_retention"},
    ),
    (
        # Secondary minimum 20% and primary shortfall both give 2,000
        # pieces at 95c; blended 83c, premium 30,000c over all-primary.
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "8000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
            "min_secondary_bp": "2000",
        },
        {
            "primary_pieces": 8000,
            "secondary_pieces": 2000,
            "secondary_share_pct": "20.00",
            "total_cost_cents": 830000,
            "blended_cents_per_piece": "83.00",
            "qualification_premium_cents": 30000,
            "verdict": "dual_sourced",
        },
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "20000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
            "min_secondary_bp": "3000",
        },
        {
            "primary_pieces": 7000,
            "secondary_pieces": 3000,
            "blended_cents_per_piece": "84.50",
            "qualification_premium_cents": 45000,
            "verdict": "dual_sourced",
        },
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "6000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
        },
        {
            "primary_pieces": 6000,
            "secondary_pieces": 4000,
            "secondary_share_pct": "40.00",
            "blended_cents_per_piece": "86.00",
            "verdict": "dual_sourced",
        },
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "5000",
            "primary_capacity": "8000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
        },
        {"secondary_pieces": 0, "qualification_premium_cents": 0, "verdict": "single_sourced"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_outsourcing_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "finance")


REFUSALS = [
    (
        "make-or-buy-volume",
        {
            "fixed_setup_cents": "100000",
            "inhouse_variable_cents_per_piece": "70",
            "vendor_rate_cents_per_piece": "80",
            "reject_bp": "10000",
            "planned_pieces": "1000",
        },
        "bad_reject_rate",
    ),
    (
        "capacity-reservation-cost",
        {
            "reserved_pieces_per_day": "1000",
            "days": "20",
            "reservation_fee_cents_per_piece": "10",
            "utilisation_bp": "7500",
            "spot_premium_cents_per_piece": "0",
        },
        "out_of_range",
    ),
    (
        "expedite-premium",
        {
            "pieces": "5000",
            "base_rate_cents_per_piece": "80",
            "premium_bp": "2500",
            "days_saved": "0",
            "late_penalty_cents_per_day": "30000",
        },
        "out_of_range",
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "6000",
            "secondary_capacity": "3000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
        },
        "insufficient_capacity",
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "20000",
            "secondary_capacity": "1000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
            "min_secondary_bp": "2000",
        },
        "min_share_unavailable",
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "8000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "70",
        },
        "bad_rates",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_outsourcing_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    assert_calc_refusal(name, params, code)
