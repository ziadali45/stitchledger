"""Exact outcomes for commercial-model calculators."""

from __future__ import annotations

from tests.conftest import assert_calc_refusal

from stitchledger.engine import run_calc


def test_buyer_payment_behaviour_value_weighted() -> None:
    params = {
        "invoice_days_late": "0,30,60",
        "invoice_cents": "100000,200000,100000",
        "terms_days": "60",
    }
    result = run_calc("buyer-payment-behaviour", params)
    assert str(result["weighted_days_late"]) == "30.00"
    assert str(result["late_value_pct"]) == "75.00"
    assert str(result["effective_terms_days"]) == "90.00"
    assert result["verdict"] == "slow_payer"
    prompt = run_calc(
        "buyer-payment-behaviour",
        {"invoice_days_late": "0,5", "invoice_cents": "100000,100000", "terms_days": "60"},
    )
    assert prompt["verdict"] == "pays_to_terms"
    mismatch = {"invoice_days_late": "0,5", "invoice_cents": "100000", "terms_days": "60"}
    assert_calc_refusal("buyer-payment-behaviour", mismatch, "length_mismatch")


def test_discount_ladder_margin_tier_reached() -> None:
    params = {
        "tiers": "1000,5000,10000",
        "discounts_bp": "200,500,800",
        "quantity": "6000",
        "price_cents": "625",
        "cost_cents": "500",
    }
    result = run_calc("discount-ladder-margin", params)
    assert result["tier_reached"] == 5000
    assert result["discount_bp"] == 500
    assert str(result["realised_price_cents"]) == "593.75"
    assert str(result["margin_per_piece_cents"]) == "93.75"
    assert result["total_margin_cents"] == 562500
    assert result["pieces_to_next_tier"] == 4000
    assert result["verdict"] == "margin_ok"
    below = run_calc("discount-ladder-margin", {**params, "quantity": "10000", "cost_cents": "600"})
    assert below["verdict"] == "below_cost"
    unordered = {**params, "tiers": "5000,1000,10000"}
    assert_calc_refusal("discount-ladder-margin", unordered, "out_of_range")


def test_minimum_order_economics_break_even() -> None:
    params = {
        "setup_cost_cents": "250000",
        "price_cents": "625",
        "variable_cost_cents": "500",
        "quantity": "1500",
    }
    result = run_calc("minimum-order-economics", params)
    assert result["break_even_pieces"] == 2000
    assert str(result["setup_per_piece_cents"]) == "166.67"
    assert result["profit_at_quantity_cents"] == -62500
    assert result["verdict"] == "below_minimum"
    economic = run_calc("minimum-order-economics", {**params, "quantity": "3000"})
    assert economic["verdict"] == "economic"
    assert economic["profit_at_quantity_cents"] == 125000
    assert_calc_refusal(
        "minimum-order-economics", {**params, "price_cents": "500"}, "below_variable_cost"
    )


def test_price_elasticity_margin_cut_loses() -> None:
    # 5% cut at elasticity 1.5 lifts volume 7.5% but margin per piece
    # falls from 125c to 93.75c; total margin drops.
    params = {
        "price_cut_bp": "500",
        "elasticity": "1.5",
        "price_cents": "625",
        "cost_cents": "500",
        "quantity": "10000",
    }
    result = run_calc("price-elasticity-margin", params)
    assert str(result["new_price_cents"]) == "593.75"
    assert str(result["new_quantity"]) == "10750.00"
    assert result["margin_before_cents"] == 1250000
    assert result["margin_after_cents"] == 1007813
    assert result["verdict"] == "cut_loses"
    elastic = run_calc("price-elasticity-margin", {**params, "elasticity": "8"})
    assert elastic["verdict"] == "cut_pays"
