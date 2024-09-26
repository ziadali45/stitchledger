"""Exact outcomes for trade-risk calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        # Discount 1,000,000 x 6% x 90/360 = 15,000c; with fees the
        # 20,000c cost on 980,000c proceeds annualises to 8.16%.
        "forfaiting-cost",
        {
            "receivable_cents": "1000000",
            "discount_bp": "600",
            "days_to_maturity": "90",
            "fees_cents": "5000",
        },
        {
            "discount_cents": "15000",
            "total_cost_cents": "20000",
            "proceeds_cents": "980000",
            "effective_annual_pct": "8.16",
            "verdict": "forfaiting_priced",
        },
    ),
    (
        "forfaiting-cost",
        {"receivable_cents": "1000000", "discount_bp": "1800", "days_to_maturity": "180"},
        {
            "discount_cents": "90000",
            "proceeds_cents": "910000",
            "effective_annual_pct": "19.78",
            "verdict": "expensive_forfaiting",
        },
    ),
    (
        # Interest 800,000 x 9% x 120/365 = 23,671c on an 80% advance.
        "packing-credit-interest",
        {"loan_cents": "800000", "annual_bp": "900", "days": "120", "order_value_cents": "1000000"},
        {
            "interest_cents": "23671",
            "advance_cover_pct": "80.00",
            "interest_pct_of_order": "2.37",
            "repayment_cents": "823671",
            "verdict": "packing_credit_priced",
        },
    ),
    (
        "packing-credit-interest",
        {
            "loan_cents": "1200000",
            "annual_bp": "900",
            "days": "120",
            "order_value_cents": "1000000",
        },
        {
            "interest_cents": "35507",
            "advance_cover_pct": "120.00",
            "interest_pct_of_order": "3.55",
            "repayment_cents": "1235507",
            "verdict": "over_advanced",
        },
    ),
    (
        # Fee 7,500 + financing 2,000,000 x 12% x 14/365 = 9,205
        # + storage 14 x 2,000 = 28,000. Total 44,705c, 2.24% of value.
        "document-discrepancy-cost",
        {
            "shipment_value_cents": "2000000",
            "discrepancy_fee_cents": "7500",
            "delay_days": "14",
            "annual_bp": "1200",
            "storage_cents_per_day": "2000",
        },
        {
            "financing_cost_cents": "9205",
            "storage_cost_cents": 28000,
            "total_cost_cents": "44705",
            "total_pct_of_shipment": "2.24",
            "verdict": "discrepancy_costly",
        },
    ),
    (
        "document-discrepancy-cost",
        {
            "shipment_value_cents": "2000000",
            "discrepancy_fee_cents": "2500",
            "delay_days": "2",
            "annual_bp": "600",
        },
        {
            "financing_cost_cents": "658",
            "total_cost_cents": "3158",
            "total_pct_of_shipment": "0.16",
            "verdict": "discrepancy_absorbed",
        },
    ),
    (
        # Premium 0.8% of 2,000,000 = 16,000c. Expected loss
        # 2,000,000 x 3% x 60% unrecovered = 36,000c, 90% covered.
        "export-credit-cover",
        {
            "receivable_cents": "2000000",
            "premium_bp": "80",
            "cover_bp": "9000",
            "default_bp": "300",
            "recovery_bp": "4000",
        },
        {
            "premium_cents": "16000",
            "insured_cents": "1800000",
            "expected_loss_cents": "36000",
            "expected_covered_cents": "32400",
            "retained_expected_loss_cents": "3600",
            "net_expected_benefit_cents": "16400",
            "verdict": "cover_pays_expected",
        },
    ),
    (
        "export-credit-cover",
        {
            "receivable_cents": "2000000",
            "premium_bp": "80",
            "cover_bp": "9000",
            "default_bp": "50",
            "recovery_bp": "5000",
        },
        {
            "expected_loss_cents": "5000",
            "expected_covered_cents": "4500",
            "net_expected_benefit_cents": "-11500",
            "verdict": "premium_exceeds_expected",
        },
    ),
    (
        # Cycle cost 300,000 fee + 10 days x 20,000 staff = 500,000c
        # over twelve months and fifty orders.
        "certificate-renewal-plan",
        {
            "audit_fee_cents": "300000",
            "validity_months": "12",
            "prep_days": "10",
            "staff_cost_cents_per_day": "20000",
            "orders_per_year": "50",
            "months_until_expiry": "2",
        },
        {
            "cycle_cost_cents": 500000,
            "annualised_cost_cents": "500000",
            "monthly_accrual_cents": "41667",
            "cost_cents_per_order": "10000",
            "verdict": "renewal_urgent",
        },
    ),
    (
        "certificate-renewal-plan",
        {
            "audit_fee_cents": "300000",
            "validity_months": "12",
            "prep_days": "10",
            "staff_cost_cents_per_day": "20000",
            "orders_per_year": "50",
            "months_until_expiry": "5",
        },
        {"annualised_cost_cents": "500000", "verdict": "plan_renewal"},
    ),
    (
        # 700,000c cycle over 36 months annualises to 233,333c.
        "certificate-renewal-plan",
        {
            "audit_fee_cents": "600000",
            "validity_months": "36",
            "prep_days": "5",
            "staff_cost_cents_per_day": "20000",
            "orders_per_year": "100",
            "months_until_expiry": "18",
        },
        {
            "cycle_cost_cents": 700000,
            "annualised_cost_cents": "233333",
            "monthly_accrual_cents": "19444",
            "cost_cents_per_order": "2333",
            "verdict": "certificate_current",
        },
    ),
    (
        # Expected spot 6,000 x (1 + 20% x 50%) = 6,600c per cbm.
        # Lock at 6,300c plus 20,000c fee breaks even at 66.67 cbm.
        "freight-rate-lock",
        {
            "cbm": "100",
            "current_rate_cents_per_cbm": "6000",
            "locked_rate_cents_per_cbm": "6300",
            "lock_fee_cents": "20000",
            "expected_increase_bp": "2000",
            "probability_bp": "5000",
        },
        {
            "expected_spot_rate_cents_per_cbm": "6600.00",
            "expected_spot_cost_cents": "660000",
            "lock_cost_cents": "650000",
            "saving_cents": "10000",
            "breakeven_cbm": "66.67",
            "verdict": "lock_pays",
        },
    ),
    (
        "freight-rate-lock",
        {
            "cbm": "10",
            "current_rate_cents_per_cbm": "6000",
            "locked_rate_cents_per_cbm": "6300",
            "lock_fee_cents": "20000",
            "expected_increase_bp": "2000",
            "probability_bp": "5000",
        },
        {"saving_cents": "-17000", "verdict": "stay_spot"},
    ),
    (
        "freight-rate-lock",
        {
            "cbm": "60",
            "current_rate_cents_per_cbm": "6000",
            "locked_rate_cents_per_cbm": "6300",
            "lock_fee_cents": "18000",
            "expected_increase_bp": "2000",
            "probability_bp": "5000",
        },
        {"saving_cents": "0", "breakeven_cbm": "60.00", "verdict": "break_even"},
    ),
    (
        "freight-rate-lock",
        {
            "cbm": "100",
            "current_rate_cents_per_cbm": "6000",
            "locked_rate_cents_per_cbm": "6300",
            "lock_fee_cents": "20000",
            "expected_increase_bp": "0",
            "probability_bp": "5000",
        },
        {
            "expected_spot_rate_cents_per_cbm": "6000.00",
            "breakeven_cbm": None,
            "verdict": "stay_spot",
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_trade_risk_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "finance")


REFUSALS = [
    (
        "forfaiting-cost",
        {"receivable_cents": "100000", "discount_bp": "10000", "days_to_maturity": "360"},
        "discount_exceeds_receivable",
    ),
    (
        "packing-credit-interest",
        {"loan_cents": "0", "annual_bp": "900", "days": "120", "order_value_cents": "1000000"},
        "out_of_range",
    ),
    (
        "document-discrepancy-cost",
        {
            "shipment_value_cents": "0",
            "discrepancy_fee_cents": "7500",
            "delay_days": "14",
            "annual_bp": "1200",
        },
        "out_of_range",
    ),
    (
        "export-credit-cover",
        {"receivable_cents": "0", "premium_bp": "80", "cover_bp": "9000", "default_bp": "300"},
        "out_of_range",
    ),
    (
        "certificate-renewal-plan",
        {
            "audit_fee_cents": "300000",
            "validity_months": "0",
            "prep_days": "10",
            "staff_cost_cents_per_day": "20000",
            "orders_per_year": "50",
            "months_until_expiry": "2",
        },
        "out_of_range",
    ),
    (
        "freight-rate-lock",
        {
            "cbm": "0",
            "current_rate_cents_per_cbm": "6000",
            "locked_rate_cents_per_cbm": "6300",
            "lock_fee_cents": "20000",
            "expected_increase_bp": "2000",
            "probability_bp": "5000",
        },
        "out_of_range",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_trade_risk_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    assert_calc_refusal(name, params, code)
