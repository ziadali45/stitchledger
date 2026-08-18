"""Exact outcomes for commercial-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

COMMERCIAL_CASES = calc_rows(
    "buyer-payment-behaviour|invoice_days_late,invoice_cents,terms_days",
    "0,30,60;100000,200000,100000;60|weighted_days_late=30.00;late_value_pct=75.00;"
    "effective_terms_days=90.00;verdict=slow_payer",
    "0,5;100000,100000;60|verdict=pays_to_terms",
    "discount-ladder-margin|tiers,discounts_bp,quantity,price_cents,cost_cents",
    "1000,5000,10000;200,500,800;6000;625;500|tier_reached=5000;discount_bp=500;"
    "realised_price_cents=593.75;margin_per_piece_cents=93.75;total_margin_cents=562500;"
    "pieces_to_next_tier=4000;verdict=margin_ok",
    "1000,5000,10000;200,500,800;10000;625;600|verdict=below_cost",
    "minimum-order-economics|setup_cost_cents,price_cents,variable_cost_cents,quantity",
    "250000;625;500;1500|break_even_pieces=2000;setup_per_piece_cents=166.67;"
    "profit_at_quantity_cents=-62500;verdict=below_minimum",
    "250000;625;500;3000|verdict=economic;profit_at_quantity_cents=125000",
    # 5% cut at elasticity 1.5 lifts volume 7.5% but margin per piece
    # falls from 125c to 93.75c; total margin drops.
    "price-elasticity-margin|price_cut_bp,elasticity,price_cents,cost_cents,quantity",
    "500;1.5;625;500;10000|new_price_cents=593.75;new_quantity=10750.00;"
    "margin_before_cents=1250000;margin_after_cents=1007813;verdict=cut_loses",
    "500;8;625;500;10000|verdict=cut_pays",
    "currency-exposure-netting|receivables_cents,payables_cents,hedge_bp",
    "500000,200000;300000,250000;5000|net_by_currency_cents=200000,-50000;"
    "gross_net_exposure_cents=250000;residual_after_hedge_cents=125000;verdict=exposed",
    "500000,200000;300000,250000;10000|verdict=covered",
    "lc-utilisation-cost|lc_value_cents,utilised_cents,fee_bp,days",
    "1000000;600000;150;90|utilisation_pct=60.00;fee_cents=3750;effective_fee_bp=62.50;"
    "verdict=lc_underused",
    "order-book-cover|open_order_pieces,monthly_capacity_pieces",
    "450000;100000|cover_months=4.50;gap_to_three_months=-150000;verdict=book_healthy",
    "100000;100000|verdict=book_thin",
    "900000;100000|verdict=book_overfull",
    "fabric-commitment-ratio|committed_fabric_cents,open_order_value_cents,deposit_bp",
    "400000;1000000;2000|commitment_pct_of_order_value=40.00;deposit_cash_cents=200000;"
    "uncovered_commitment_cents=200000;verdict=commitment_covered",
    "400000;1000000;0|verdict=commitment_exposed",
)

COMMERCIAL_REFUSALS = refusal_rows(
    "buyer-payment-behaviour|invoice_days_late=0,5;invoice_cents=100000;terms_days=60|"
    "length_mismatch",
    "discount-ladder-margin|tiers=5000,1000,10000;discounts_bp=200,500,800;quantity=6000;"
    "price_cents=625;cost_cents=500",
    "minimum-order-economics|setup_cost_cents=250000;price_cents=500;variable_cost_cents=500;"
    "quantity=1500|below_variable_cost",
    "currency-exposure-netting|receivables_cents=500000;payables_cents=1,2|length_mismatch",
    "lc-utilisation-cost|lc_value_cents=1000000;utilised_cents=1100000;fee_bp=150;days=90",
)


@calc_cases(COMMERCIAL_CASES, group="finance")
def test_commercial_model_cases() -> None:
    pass


@calc_refusals(COMMERCIAL_REFUSALS)
def test_commercial_model_refusals() -> None:
    pass
