"""Exact outcomes for commercial-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_buyer_payment_behaviour_value_weighted() -> None:
    buyer_payment_params = {
        "invoice_days_late": "0,30,60",
        "invoice_cents": "100000,200000,100000",
        "terms_days": "60",
    }
    buyer_payment_result = run_calc("buyer-payment-behaviour", buyer_payment_params)
    assert str(buyer_payment_result["weighted_days_late"]) == "30.00"
    assert str(buyer_payment_result["late_value_pct"]) == "75.00"
    assert str(buyer_payment_result["effective_terms_days"]) == "90.00"
    assert buyer_payment_result["verdict"] == "slow_payer"
    prompt = run_calc(
        "buyer-payment-behaviour",
        {"invoice_days_late": "0,5", "invoice_cents": "100000,100000", "terms_days": "60"},
    )
    assert prompt["verdict"] == "pays_to_terms"
    mismatch = {"invoice_days_late": "0,5", "invoice_cents": "100000", "terms_days": "60"}
    assert_calc_refusal("buyer-payment-behaviour", mismatch, "length_mismatch")


def test_discount_ladder_margin_tier_reached() -> None:
    discount_ladder_params = {
        "tiers": "1000,5000,10000",
        "discounts_bp": "200,500,800",
        "quantity": "6000",
        "price_cents": "625",
        "cost_cents": "500",
    }
    discount_ladder_result = run_calc("discount-ladder-margin", discount_ladder_params)
    assert discount_ladder_result["tier_reached"] == 5000
    assert discount_ladder_result["discount_bp"] == 500
    assert str(discount_ladder_result["realised_price_cents"]) == "593.75"
    assert str(discount_ladder_result["margin_per_piece_cents"]) == "93.75"
    assert discount_ladder_result["total_margin_cents"] == 562500
    assert discount_ladder_result["pieces_to_next_tier"] == 4000
    assert discount_ladder_result["verdict"] == "margin_ok"
    below = run_calc(
        "discount-ladder-margin",
        {**discount_ladder_params, "quantity": "10000", "cost_cents": "600"},
    )
    assert below["verdict"] == "below_cost"
    unordered = {**discount_ladder_params, "tiers": "5000,1000,10000"}
    assert_calc_refusal("discount-ladder-margin", unordered, "out_of_range")


def test_minimum_order_economics_break_even() -> None:
    minimum_order_params = {
        "setup_cost_cents": "250000",
        "price_cents": "625",
        "variable_cost_cents": "500",
        "quantity": "1500",
    }
    minimum_order_result = run_calc("minimum-order-economics", minimum_order_params)
    assert minimum_order_result["break_even_pieces"] == 2000
    assert str(minimum_order_result["setup_per_piece_cents"]) == "166.67"
    assert minimum_order_result["profit_at_quantity_cents"] == -62500
    assert minimum_order_result["verdict"] == "below_minimum"
    economic = run_calc("minimum-order-economics", {**minimum_order_params, "quantity": "3000"})
    assert economic["verdict"] == "economic"
    assert economic["profit_at_quantity_cents"] == 125000
    assert_calc_refusal(
        "minimum-order-economics",
        {**minimum_order_params, "price_cents": "500"},
        "below_variable_cost",
    )


def test_price_elasticity_margin_cut_loses() -> None:
    # 5% cut at elasticity 1.5 lifts volume 7.5% but margin per piece
    # falls from 125c to 93.75c; total margin drops.
    price_elasticity_params = {
        "price_cut_bp": "500",
        "elasticity": "1.5",
        "price_cents": "625",
        "cost_cents": "500",
        "quantity": "10000",
    }
    price_elasticity_result = run_calc("price-elasticity-margin", price_elasticity_params)
    assert str(price_elasticity_result["new_price_cents"]) == "593.75"
    assert str(price_elasticity_result["new_quantity"]) == "10750.00"
    assert price_elasticity_result["margin_before_cents"] == 1250000
    assert price_elasticity_result["margin_after_cents"] == 1007813
    assert price_elasticity_result["verdict"] == "cut_loses"
    elastic = run_calc("price-elasticity-margin", {**price_elasticity_params, "elasticity": "8"})
    assert elastic["verdict"] == "cut_pays"


def test_currency_exposure_netting_offsets_by_currency() -> None:
    currency_exposure_params = {
        "receivables_cents": "500000,200000",
        "payables_cents": "300000,250000",
        "hedge_bp": "5000",
    }
    currency_exposure_result = run_calc("currency-exposure-netting", currency_exposure_params)
    assert currency_exposure_result["net_by_currency_cents"] == "200000,-50000"
    assert currency_exposure_result["gross_net_exposure_cents"] == 250000
    assert currency_exposure_result["residual_after_hedge_cents"] == 125000
    assert currency_exposure_result["verdict"] == "exposed"
    covered = run_calc(
        "currency-exposure-netting", {**currency_exposure_params, "hedge_bp": "10000"}
    )
    assert covered["verdict"] == "covered"
    mismatch = {"receivables_cents": "500000", "payables_cents": "1,2"}
    assert_calc_refusal("currency-exposure-netting", mismatch, "length_mismatch")


def test_lc_utilisation_cost_effective_fee() -> None:
    lc_utilisation_params = {
        "lc_value_cents": "1000000",
        "utilised_cents": "600000",
        "fee_bp": "150",
        "days": "90",
    }
    lc_utilisation_result = run_calc("lc-utilisation-cost", lc_utilisation_params)
    assert str(lc_utilisation_result["utilisation_pct"]) == "60.00"
    assert lc_utilisation_result["fee_cents"] == 3750
    assert str(lc_utilisation_result["effective_fee_bp"]) == "62.50"
    assert lc_utilisation_result["verdict"] == "lc_underused"
    assert_calc_refusal(
        "lc-utilisation-cost",
        {**lc_utilisation_params, "utilised_cents": "1100000"},
        "out_of_range",
    )


def test_order_book_cover_bands() -> None:
    healthy = run_calc(
        "order-book-cover", {"open_order_pieces": "450000", "monthly_capacity_pieces": "100000"}
    )
    assert str(healthy["cover_months"]) == "4.50"
    assert healthy["gap_to_three_months"] == -150000
    assert healthy["verdict"] == "book_healthy"
    thin = run_calc(
        "order-book-cover", {"open_order_pieces": "100000", "monthly_capacity_pieces": "100000"}
    )
    assert thin["verdict"] == "book_thin"
    overfull = run_calc(
        "order-book-cover", {"open_order_pieces": "900000", "monthly_capacity_pieces": "100000"}
    )
    assert overfull["verdict"] == "book_overfull"


def test_fabric_commitment_ratio_uncovered_share() -> None:
    fabric_commitment_params = {
        "committed_fabric_cents": "400000",
        "open_order_value_cents": "1000000",
        "deposit_bp": "2000",
    }
    fabric_commitment_result = run_calc("fabric-commitment-ratio", fabric_commitment_params)
    assert str(fabric_commitment_result["commitment_pct_of_order_value"]) == "40.00"
    assert fabric_commitment_result["deposit_cash_cents"] == 200000
    assert fabric_commitment_result["uncovered_commitment_cents"] == 200000
    assert fabric_commitment_result["verdict"] == "commitment_covered"
    exposed = run_calc("fabric-commitment-ratio", {**fabric_commitment_params, "deposit_bp": "0"})
    assert exposed["verdict"] == "commitment_exposed"
