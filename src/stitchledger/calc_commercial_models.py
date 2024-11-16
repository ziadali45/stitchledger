"""Commercial-model arithmetic: buyer terms, ladders and exposure.

Price is only half a garment deal; payment behaviour, discount
ladders, minimum quantities and currency exposure decide what the
factory actually keeps. Each calculator states its inputs so a
merchandiser can defend the number to the buyer across the table.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    decimal_list,
    grouped,
    int_list,
    paired_lengths,
    pct,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("finance")


@C("invoice_days_late:t invoice_cents:t terms_days:i")
def buyer_payment_behaviour(values: Values) -> dict[str, object]:
    """Value-weighted days late across a buyer's settled invoices.

    A small invoice paid on time must not hide a large one paid two
    months late, so lateness weights by invoice value. The score
    compares weighted lateness with contracted terms and names the
    share of value that arrived late at all.
    """
    days_late = decimal_list(values, "invoice_days_late")
    amounts = decimal_list(values, "invoice_cents")
    invoices = paired_lengths(days_late, amounts, "invoice_days_late/invoice_cents")
    terms = positive_int(values, "terms_days")
    total_value = sum(amounts, Decimal(0))
    if total_value <= 0:
        raise unusable("out_of_range", "invoice_cents must total a positive value")
    weighted_late = (
        sum((days_late[slot] * amounts[slot] for slot in range(invoices)), Decimal(0)) / total_value
    )
    late_value = sum((amounts[slot] for slot in range(invoices) if days_late[slot] > 0), Decimal(0))
    worst = max(days_late)
    return {
        "invoices": invoices,
        "weighted_days_late": v.quantize(weighted_late),
        "late_value_pct": pct(late_value, total_value),
        "worst_days_late": v.quantize(worst),
        "effective_terms_days": v.quantize(Decimal(terms) + weighted_late),
        "verdict": "slow_payer" if weighted_late > 15 else "pays_to_terms",
    }


@C("tiers:t discounts_bp:t quantity:i price_cents:i cost_cents:i")
def discount_ladder_margin(values: Values) -> dict[str, object]:
    """Margin at the discount tier a stated quantity actually reaches.

    Buyers negotiate ladders by volume; the tier reached decides the
    realised price, and the next tier's quantity gap prices what one
    more increment of volume would cost in discount on every piece.
    """
    tiers = int_list(values, "tiers")
    discounts = int_list(values, "discounts_bp")
    paired_lengths(tiers, discounts, "tiers/discounts_bp")
    quantity = positive_int(values, "quantity")
    price = Decimal(positive_int(values, "price_cents"))
    cost = Decimal(positive_int(values, "cost_cents"))
    if tiers != sorted(tiers) or any(tier <= 0 for tier in tiers):
        raise unusable("out_of_range", "tiers must be positive and ascending")
    reached = [slot for slot, tier in enumerate(tiers) if quantity >= tier]
    discount_bp = discounts[reached[-1]] if reached else 0
    if not 0 <= discount_bp < 10000:
        raise unusable("out_of_range", "discounts_bp entries must be inside 0..9999")
    realised = price * (1 - Decimal(discount_bp) / 10000)
    margin_each = realised - cost
    next_tier = next((tier for tier in tiers if tier > quantity), None)
    return {
        "quantity": quantity,
        "tier_reached": tiers[reached[-1]] if reached else 0,
        "discount_bp": discount_bp,
        "realised_price_cents": v.quantize(realised),
        "margin_per_piece_cents": v.quantize(margin_each),
        "total_margin_cents": ceil(margin_each * quantity),
        "pieces_to_next_tier": next_tier - quantity if next_tier else 0,
        "verdict": "below_cost" if margin_each < 0 else "margin_ok",
    }


@C("setup_cost_cents:i price_cents:i variable_cost_cents:i quantity:i")
def minimum_order_economics(values: Values) -> dict[str, object]:
    """Break-even quantity once style setup cost is spread over the order.

    Sampling, pattern, marker and line setup are fixed per style; the
    minimum economic quantity divides that setup by unit margin, and
    a stated quantity below it loses money however efficient sewing is.
    """
    setup = Decimal(positive_int(values, "setup_cost_cents"))
    price = Decimal(positive_int(values, "price_cents"))
    variable = Decimal(positive_int(values, "variable_cost_cents"))
    quantity = positive_int(values, "quantity")
    margin_each = price - variable
    if margin_each <= 0:
        raise unusable("below_variable_cost", "price does not cover variable cost per piece")
    break_even = setup / margin_each
    profit = margin_each * quantity - setup
    return {
        "margin_per_piece_cents": v.quantize(margin_each),
        "break_even_pieces": ceil(break_even),
        "setup_per_piece_cents": v.quantize(setup / quantity),
        "profit_at_quantity_cents": ceil(profit),
        "verdict": "below_minimum" if quantity < break_even else "economic",
    }


@C("price_cut_bp:bp elasticity price_cents:i cost_cents:i quantity:i")
def price_elasticity_margin(values: Values) -> dict[str, object]:
    """Margin effect of a price cut under stated demand elasticity.

    Quantity responds by elasticity times the price change; total
    margin after the move is compared with before, because a price
    cut that wins volume can still lose money on every extra piece
    the line must sew at the thinner margin.
    """
    change = -bp_frac(values, "price_cut_bp")
    elasticity = d(values, "elasticity")
    if elasticity < 0:
        raise unusable("out_of_range", "elasticity is stated as a positive magnitude")
    price = Decimal(positive_int(values, "price_cents"))
    cost = Decimal(positive_int(values, "cost_cents"))
    quantity = Decimal(positive_int(values, "quantity"))
    new_price = price * (1 + change)
    if new_price <= 0:
        raise unusable("out_of_range", "price change drives price to zero or below")
    new_quantity = quantity * (1 - elasticity * change)
    if new_quantity < 0:
        raise unusable("out_of_range", "elasticity response drives quantity below zero")
    margin_before = (price - cost) * quantity
    margin_after = (new_price - cost) * new_quantity
    return {
        "new_price_cents": v.quantize(new_price),
        "new_quantity": v.quantize(new_quantity),
        "margin_before_cents": ceil(margin_before),
        "margin_after_cents": ceil(margin_after),
        "margin_change_cents": ceil(margin_after - margin_before),
        "verdict": "cut_pays" if margin_after > margin_before else "cut_loses",
    }


COMMERCIAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
