"""Exact outcomes for trade-finance calculators.

Hand-derived: $10,000 at 7.30% for 50 days discounts $100.00;
preference saving 8% of $20,000 less $300 compliance nets $1,300;
VAT $5,000 at 7.30% for 100 days costs $100.00 of capital.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

TRADE_FINANCE_CASES = [
    (
        "supply-chain-finance-cost",
        {"invoice_value": "10000.00", "annual_rate_bp": "730", "days_early": "50"},
        {"discount_cents": 10000, "supplier_receives_cents": 990000},
    ),
    (
        "tariff-preference-margin",
        {
            "fob_value": "20000.00",
            "standard_duty_bp": "1200",
            "preference_duty_bp": "400",
            "compliance_cost": "300.00",
        },
        {"duty_saved_cents": 160000, "net_saved_cents": 130000, "verdict": "preference_pays"},
    ),
    (
        "tariff-preference-margin",
        {
            "fob_value": "2000.00",
            "standard_duty_bp": "1200",
            "preference_duty_bp": "400",
            "compliance_cost": "300.00",
        },
        {"net_saved_cents": -14000, "verdict": "ship_standard_duty"},
    ),
    (
        "bonded-warehouse-saving",
        {
            "goods_value": "50000.00",
            "duty_bp": "1000",
            "storage_days": "73",
            "capital_rate_bp": "730",
        },
        {"duty_deferred_cents": 500000, "capital_saving_cents": 7300},
    ),
    (
        "vat-recovery-timing",
        {"vat_paid": "5000.00", "recovery_days": "100", "capital_rate_bp": "730"},
        {"timing_cost_cents": 10000, "verdict": "vat_cash_trap"},
    ),
    (
        "transfer-pricing-margin",
        {"transfer_price": "11.00", "market_price": "10.00", "units": "1000"},
        {"deviation_pct": "10.00", "exposure_cents": 100000, "verdict": "adjustment_risk"},
    ),
    (
        "transfer-pricing-margin",
        {"transfer_price": "10.20", "market_price": "10.00", "units": "1000"},
        {"deviation_pct": "2.00", "verdict": "arms_length"},
    ),
    (
        "tooling-amortisation",
        {"tooling_cost": "2000.00", "garments": "5000", "margin_per_garment": "0.50"},
        {"tooling_cents_per_garment": "40.00", "garments_to_recover": 4000},
    ),
    (
        "outlet-clearance-recovery",
        {"stock_value": "10000.00", "clearance_bp": "4000", "holding_cost": "1000.00"},
        {"recovered_cents": 400000, "net_recovery_cents": 300000, "verdict": "clear_now"},
    ),
    (
        "royalty-advance-recoupment",
        {"advance": "5000.00", "royalty_bp": "500", "sales_value": "80000.00"},
        {"royalty_earned_cents": 400000, "sales_to_recoup_cents": 10000000},
    ),
    (
        "sample-cost-sharing",
        {"sample_cost": "2000.00", "buyer_share_bp": "5000", "samples": "10"},
        {"buyer_share_cents": 100000, "factory_cost_per_sample_cents": "10000.00"},
    ),
    (
        "chargeback-appeal-value",
        {"chargeback": "3000.00", "appeal_cost": "500.00", "success_bp": "5000"},
        {"expected_recovery_cents": 150000, "expected_net_cents": 100000},
    ),
    (
        "credit-note-ageing-cost",
        {"credit_note": "10000.00", "age_days": "100", "capital_rate_bp": "730"},
        {"ageing_cost_cents": 20000, "verdict": "note_stale"},
    ),
    (
        "fx-hedge-coverage",
        {"exposure": "100000.00", "hedged": "90000.00", "hedge_cost_bp": "50"},
        {"coverage_pct": "90.00", "unhedged_cents": 1000000, "hedge_cost_cents": 45000},
    ),
]

TRADE_FINANCE_REFUSALS = [
    (
        "supply-chain-finance-cost",
        {"invoice_value": "0", "annual_rate_bp": "730", "days_early": "50"},
    )
]


@calc_cases(TRADE_FINANCE_CASES, group="finance")
def test_trade_finance_exact_outcomes() -> None:
    """Trade-finance case table above carries the exact assertions."""


@calc_refusals(TRADE_FINANCE_REFUSALS)
def test_trade_finance_refusals() -> None:
    """Trade-finance refusal table above carries the typed codes."""
