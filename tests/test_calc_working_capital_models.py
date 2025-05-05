"""Working-capital calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

CAPITAL_CASES = [
    (
        "receivables-days-sales",
        {"receivables": "500000.00", "annual_sales": "3650000.00", "terms_days": "45"},
        {"days_outstanding": "50.00", "excess_days": "5.00", "verdict": "collections_slow"},
    ),
    (
        "payables-days-cost",
        {"payables": "300000.00", "annual_purchases": "3650000.00", "terms_days": "60"},
        {"days_outstanding": "30.00", "verdict": "payables_held"},
    ),
    (
        "inventory-turnover-value",
        {"inventory_value": "500000.00", "annual_cost": "2000000.00"},
        {"turns_per_year": "4.00", "days_of_stock": "91.25", "verdict": "stock_heavy"},
    ),
    (
        "early-payment-discount",
        {
            "invoice": "100000.00",
            "discount_bp": "200",
            "days_early": "20",
            "annual_rate_bp": "1200",
        },
        {"discount_cents": 200000, "verdict": "discount_worth_taking"},
    ),
    (
        "overdraft-utilisation-cost",
        {"limit": "500000.00", "drawn": "450000.00", "rate_bp": "1500", "days": "30"},
        {"utilisation_pct": "90.00", "verdict": "headroom_thin"},
    ),
    (
        "credit-insurance-premium",
        {"insured_sales": "1000000.00", "premium_bp": "40", "cover_bp": "9000"},
        {"premium_cents": 400000, "covered_cents": 90000000, "verdict": "cover_full"},
    ),
    (
        "growth-funding-need",
        {"sales": "1000000.00", "gross_margin_bp": "1500", "working_capital_bp": "2000"},
        {"funding_gap_cents": 5000000, "verdict": "growth_hungry"},
    ),
    (
        "term-loan-payment",
        {"principal": "120000.00", "rate_bp": "0", "months": "12"},
        {"monthly_payment_cents": 1000000, "total_interest_cents": 0},
    ),
    (
        "cash-runway-months",
        {"cash": "300000.00", "monthly_burn": "100000.00"},
        {"runway_months": "3.00", "verdict": "runway_held"},
    ),
    (
        "bad-debt-provision",
        {"receivables": "500000.00", "overdue": "100000.00", "provision_bp": "2500"},
        {"provision_cents": 2500000, "overdue_share_pct": "20.00"},
    ),
    (
        "stock-obsolescence-charge",
        {"stock_value": "400000.00", "obsolescence_bp": "1200", "months": "6"},
        {"annual_charge_cents": 4800000, "period_charge_cents": 2400000},
    ),
    (
        "receivables-funding-cost",
        {"sales": "3650000.00", "collection_days": "50", "cost_of_capital_bp": "1200"},
        {"carried_cents": 50000000, "funding_cost_cents": 6000000},
    ),
]

CAPITAL_REFUSALS = [
    (
        "overdraft-utilisation-cost",
        {"limit": "100.00", "drawn": "200.00", "rate_bp": "1500", "days": "30"},
    ),
    ("inventory-turnover-value", {"inventory_value": "0", "annual_cost": "2000000.00"}),
    ("bad-debt-provision", {"receivables": "100.00", "overdue": "200.00", "provision_bp": "2500"}),
]


@calc_cases(CAPITAL_CASES, "finance")
def test_working_capital_cases() -> None:
    pass


@calc_refusals(CAPITAL_REFUSALS)
def test_working_capital_refusals() -> None:
    pass
