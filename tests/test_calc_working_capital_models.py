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
]

CAPITAL_REFUSALS = [
    (
        "overdraft-utilisation-cost",
        {"limit": "100.00", "drawn": "200.00", "rate_bp": "1500", "days": "30"},
    ),
    ("inventory-turnover-value", {"inventory_value": "0", "annual_cost": "2000000.00"}),
]


@calc_cases(CAPITAL_CASES, "finance")
def test_working_capital_cases() -> None:
    pass


@calc_refusals(CAPITAL_REFUSALS)
def test_working_capital_refusals() -> None:
    pass
