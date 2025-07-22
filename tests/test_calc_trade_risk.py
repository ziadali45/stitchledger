"""Exact outcomes for trade-risk calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

TRADE_RISK_CASES = (
    calc_table(
        "forfaiting-cost",
        ("receivable_cents", "discount_bp", "days_to_maturity", "fees_cents"),
        [
            (
                ("1000000", "600", "90", "5000"),
                {
                    "discount_cents": "15000",
                    "total_cost_cents": "20000",
                    "proceeds_cents": "980000",
                    "effective_annual_pct": "8.16",
                    "verdict": "forfaiting_priced",
                },
            ),
            (
                ("1000000", "1800", "180", None),
                {
                    "discount_cents": "90000",
                    "proceeds_cents": "910000",
                    "effective_annual_pct": "19.78",
                    "verdict": "expensive_forfaiting",
                },
            ),
        ],
    )
    + calc_table(
        "packing-credit-interest",
        ("loan_cents", "annual_bp", "days", "order_value_cents"),
        [
            (
                ("800000", "900", "120", "1000000"),
                {
                    "interest_cents": "23671",
                    "advance_cover_pct": "80.00",
                    "interest_pct_of_order": "2.37",
                    "repayment_cents": "823671",
                    "verdict": "packing_credit_priced",
                },
            ),
            (
                ("1200000", "900", "120", "1000000"),
                {
                    "interest_cents": "35507",
                    "advance_cover_pct": "120.00",
                    "interest_pct_of_order": "3.55",
                    "repayment_cents": "1235507",
                    "verdict": "over_advanced",
                },
            ),
        ],
    )
    + calc_table(
        "document-discrepancy-cost",
        (
            "shipment_value_cents",
            "discrepancy_fee_cents",
            "delay_days",
            "annual_bp",
            "storage_cents_per_day",
        ),
        [
            (
                ("2000000", "7500", "14", "1200", "2000"),
                {
                    "financing_cost_cents": "9205",
                    "storage_cost_cents": 28000,
                    "total_cost_cents": "44705",
                    "total_pct_of_shipment": "2.24",
                    "verdict": "discrepancy_costly",
                },
            ),
            (
                ("2000000", "2500", "2", "600", None),
                {
                    "financing_cost_cents": "658",
                    "total_cost_cents": "3158",
                    "total_pct_of_shipment": "0.16",
                    "verdict": "discrepancy_absorbed",
                },
            ),
        ],
    )
    + calc_table(
        "export-credit-cover",
        ("receivable_cents", "premium_bp", "cover_bp", "default_bp", "recovery_bp"),
        [
            (
                ("2000000", "80", "9000", "300", "4000"),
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
                ("2000000", "80", "9000", "50", "5000"),
                {
                    "expected_loss_cents": "5000",
                    "expected_covered_cents": "4500",
                    "net_expected_benefit_cents": "-11500",
                    "verdict": "premium_exceeds_expected",
                },
            ),
        ],
    )
    + calc_table(
        "certificate-renewal-plan",
        (
            "audit_fee_cents",
            "validity_months",
            "prep_days",
            "staff_cost_cents_per_day",
            "orders_per_year",
            "months_until_expiry",
        ),
        [
            (
                ("300000", "12", "10", "20000", "50", "2"),
                {
                    "cycle_cost_cents": 500000,
                    "annualised_cost_cents": "500000",
                    "monthly_accrual_cents": "41667",
                    "cost_cents_per_order": "10000",
                    "verdict": "renewal_urgent",
                },
            ),
            (
                ("300000", "12", "10", "20000", "50", "5"),
                {"annualised_cost_cents": "500000", "verdict": "plan_renewal"},
            ),
            (
                ("600000", "36", "5", "20000", "100", "18"),
                {
                    "cycle_cost_cents": 700000,
                    "annualised_cost_cents": "233333",
                    "monthly_accrual_cents": "19444",
                    "cost_cents_per_order": "2333",
                    "verdict": "certificate_current",
                },
            ),
        ],
    )
    + calc_table(
        "freight-rate-lock",
        (
            "cbm",
            "current_rate_cents_per_cbm",
            "locked_rate_cents_per_cbm",
            "lock_fee_cents",
            "expected_increase_bp",
            "probability_bp",
        ),
        [
            (
                ("100", "6000", "6300", "20000", "2000", "5000"),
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
                ("10", "6000", "6300", "20000", "2000", "5000"),
                {"saving_cents": "-17000", "verdict": "stay_spot"},
            ),
            (
                ("60", "6000", "6300", "18000", "2000", "5000"),
                {"saving_cents": "0", "breakeven_cbm": "60.00", "verdict": "break_even"},
            ),
            (
                ("100", "6000", "6300", "20000", "0", "5000"),
                {
                    "expected_spot_rate_cents_per_cbm": "6000.00",
                    "breakeven_cbm": None,
                    "verdict": "stay_spot",
                },
            ),
        ],
    )
)


@calc_cases(TRADE_RISK_CASES, "finance")
def test_trade_risk_calculator_exact_outcomes() -> None:
    pass


TRADE_RISK_REFUSALS = [
    (
        "forfaiting-cost",
        {"receivable_cents": "100000", "discount_bp": "10000", "days_to_maturity": "360"},
        "discount_exceeds_receivable",
    ),
    (
        "packing-credit-interest",
        {"loan_cents": "0", "annual_bp": "900", "days": "120", "order_value_cents": "1000000"},
    ),
    (
        "document-discrepancy-cost",
        {
            "shipment_value_cents": "0",
            "discrepancy_fee_cents": "7500",
            "delay_days": "14",
            "annual_bp": "1200",
        },
    ),
    (
        "export-credit-cover",
        {"receivable_cents": "0", "premium_bp": "80", "cover_bp": "9000", "default_bp": "300"},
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
    ),
]


@calc_refusals(TRADE_RISK_REFUSALS)
def test_trade_risk_calculator_refusals() -> None:
    pass
