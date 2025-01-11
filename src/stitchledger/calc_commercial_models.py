"""Commercial-model arithmetic: buyer terms, ladders and exposure.

Price is only half a garment deal; payment behaviour, discount
ladders, minimum quantities and currency exposure decide what the
factory actually keeps. Each calculator states its inputs so a
merchandiser can defend the number to the buyer across the table.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, paired_lengths, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("invoice_days_late:t invoice_cents:t terms_days:i")
def buyer_payment_behaviour(values: Values) -> dict[str, object]:
    """Value-weighted days late across a buyer's settled invoices.

    A small invoice paid on time must not hide a large one paid two
    months late, so lateness weights by invoice value. The score
    compares weighted lateness with contracted terms and names the
    share of value that arrived late at all.
    """
    days_late = values.decimal_list("invoice_days_late")
    amounts = values.decimal_list("invoice_cents")
    invoices = paired_lengths(days_late, amounts, "invoice_days_late/invoice_cents")
    terms = values.positive_int("terms_days")
    total_value = sum(amounts, Decimal(0))
    if total_value <= 0:
        raise unusable("out_of_range", "invoice_cents must total a positive value")
    weighted_late = (
        sum((days_late[slot] * amounts[slot] for slot in range(invoices)), Decimal(0)) / total_value
    )
    late_value = sum((amounts[slot] for slot in range(invoices) if days_late[slot] > 0), Decimal(0))
    worst = max(days_late)
    return verdict_payload(
        "slow_payer" if weighted_late > 15 else "pays_to_terms",
        invoices=invoices,
        weighted_days_late=v.quantize(weighted_late),
        late_value_pct=pct(late_value, total_value),
        worst_days_late=v.quantize(worst),
        effective_terms_days=v.quantize(Decimal(terms) + weighted_late),
    )


@C("tiers:t discounts_bp:t quantity:i price_cents:i cost_cents:i")
def discount_ladder_margin(values: Values) -> dict[str, object]:
    """Margin at the discount tier a stated quantity actually reaches.

    Buyers negotiate ladders by volume; the tier reached decides the
    realised price, and the next tier's quantity gap prices what one
    more increment of volume would cost in discount on every piece.
    """
    tiers = values.int_list("tiers")
    discounts = values.int_list("discounts_bp")
    paired_lengths(tiers, discounts, "tiers/discounts_bp")
    discount_ladder_quantity = values.positive_int("quantity")
    price = Decimal(values.positive_int("price_cents"))
    cost = Decimal(values.positive_int("cost_cents"))
    if tiers != sorted(tiers) or any(tier <= 0 for tier in tiers):
        raise unusable("out_of_range", "tiers must be positive and ascending")
    reached = [slot for slot, tier in enumerate(tiers) if discount_ladder_quantity >= tier]
    discount_bp = discounts[reached[-1]] if reached else 0
    if not 0 <= discount_bp < 10000:
        raise unusable("out_of_range", "discounts_bp entries must be inside 0..9999")
    realised = price * (1 - Decimal(discount_bp) / 10000)
    margin_each = realised - cost
    next_tier = next((tier for tier in tiers if tier > discount_ladder_quantity), None)
    return verdict_payload(
        "below_cost" if margin_each < 0 else "margin_ok",
        quantity=discount_ladder_quantity,
        tier_reached=tiers[reached[-1]] if reached else 0,
        discount_bp=discount_bp,
        realised_price_cents=v.quantize(realised),
        margin_per_piece_cents=v.quantize(margin_each),
        total_margin_cents=ceil(margin_each * discount_ladder_quantity),
        pieces_to_next_tier=next_tier - discount_ladder_quantity if next_tier else 0,
    )


@C("setup_cost_cents:i price_cents:i variable_cost_cents:i quantity:i")
def minimum_order_economics(values: Values) -> dict[str, object]:
    """Break-even quantity once style setup cost is spread over the order.

    Sampling, pattern, marker and line setup are fixed per style; the
    minimum economic quantity divides that setup by unit margin, and
    a stated quantity below it loses money however efficient sewing is.
    """
    setup = Decimal(values.positive_int("setup_cost_cents"))
    price = Decimal(values.positive_int("price_cents"))
    variable = Decimal(values.positive_int("variable_cost_cents"))
    minimum_order_quantity = values.positive_int("quantity")
    margin_each = price - variable
    if margin_each <= 0:
        raise unusable("below_variable_cost", "price does not cover variable cost per piece")
    break_even = setup / margin_each
    profit = margin_each * minimum_order_quantity - setup
    return verdict_payload(
        "below_minimum" if minimum_order_quantity < break_even else "economic",
        margin_per_piece_cents=v.quantize(margin_each),
        break_even_pieces=ceil(break_even),
        setup_per_piece_cents=v.quantize(setup / minimum_order_quantity),
        profit_at_quantity_cents=ceil(profit),
    )


@C("price_cut_bp:bp elasticity price_cents:i cost_cents:i quantity:i")
def price_elasticity_margin(values: Values) -> dict[str, object]:
    """Margin effect of a price cut under stated demand elasticity.

    Quantity responds by elasticity times the price change; total
    margin after the move is compared with before, because a price
    cut that wins volume can still lose money on every extra piece
    the line must sew at the thinner margin.
    """
    change = -values.bp_frac("price_cut_bp")
    elasticity = values.decimal("elasticity")
    if elasticity < 0:
        raise unusable("out_of_range", "elasticity is stated as a positive magnitude")
    price = Decimal(values.positive_int("price_cents"))
    cost = Decimal(values.positive_int("cost_cents"))
    price_elasticity_quantity = Decimal(values.positive_int("quantity"))
    new_price = price * (1 + change)
    if new_price <= 0:
        raise unusable("out_of_range", "price change drives price to zero or below")
    new_quantity = price_elasticity_quantity * (1 - elasticity * change)
    if new_quantity < 0:
        raise unusable("out_of_range", "elasticity response drives quantity below zero")
    margin_before = (price - cost) * price_elasticity_quantity
    margin_after = (new_price - cost) * new_quantity
    return verdict_payload(
        "cut_pays" if margin_after > margin_before else "cut_loses",
        new_price_cents=v.quantize(new_price),
        new_quantity=v.quantize(new_quantity),
        margin_before_cents=ceil(margin_before),
        margin_after_cents=ceil(margin_after),
        margin_change_cents=ceil(margin_after - margin_before),
    )


@C("receivables_cents:t payables_cents:t hedge_bp:bp=0")
def currency_exposure_netting(values: Values) -> dict[str, object]:
    """Net currency exposure after offsetting receivables and payables.

    Export receivables and import payables in one currency partly
    cancel; only the net needs hedging, and the hedge share stated
    leaves a named residual instead of pretending cover is total.
    """
    receivables = values.decimal_list("receivables_cents")
    payables = values.decimal_list("payables_cents")
    if len(receivables) != len(payables):
        raise unusable(
            "length_mismatch", "receivables_cents and payables_cents must name the same currencies"
        )
    hedge = values.bp_frac("hedge_bp")
    nets = [receivables[slot] - payables[slot] for slot in range(len(receivables))]
    gross = sum((abs(net) for net in nets), Decimal(0))
    residual = gross * (1 - hedge)
    long_total = sum((net for net in nets if net > 0), Decimal(0))
    short_total = sum((-net for net in nets if net < 0), Decimal(0))
    return verdict_payload(
        "exposed" if residual > 0 and hedge < 1 else "covered",
        currencies=len(nets),
        net_by_currency_cents=",".join(str(ceil(net)) for net in nets),
        long_exposure_cents=ceil(long_total),
        short_exposure_cents=ceil(short_total),
        gross_net_exposure_cents=ceil(gross),
        residual_after_hedge_cents=ceil(residual),
    )


@C("lc_value_cents:i utilised_cents:i fee_bp:bp days:i")
def lc_utilisation_cost(values: Values) -> dict[str, object]:
    """Letter-of-credit fee cost against the share actually utilised.

    Banks charge on the LC face value; shipping under part of it
    raises the effective fee rate on goods actually moved. The
    effective basis points on utilised value is the comparable cost.
    """
    face = Decimal(values.positive_int("lc_value_cents"))
    utilised = Decimal(values.positive_int("utilised_cents"))
    if utilised > face:
        raise unusable("out_of_range", "utilised_cents cannot exceed the LC face value")
    fee_rate = values.bp_frac("fee_bp")
    lc_utilisation_days = values.positive_int("days")
    fee = face * fee_rate * Decimal(lc_utilisation_days) / Decimal(360)
    effective_bp = fee / utilised * 10000
    return verdict_payload(
        "lc_underused" if utilised * 5 < face * 4 else "lc_well_used",
        utilisation_pct=pct(utilised, face),
        fee_cents=ceil(fee),
        effective_fee_bp=v.quantize(effective_bp),
        unutilised_cents=ceil(face - utilised),
    )


@C("open_order_pieces:i monthly_capacity_pieces:i")
def order_book_cover(values: Values) -> dict[str, object]:
    """Months of line capacity already sold in the open order book.

    Cover under two months means selling must accelerate before
    lines idle; over six means new orders promise dates the floor
    cannot honour. The band is stated so both risks are visible.
    """
    open_pieces = values.positive_int("open_order_pieces")
    order_book_capacity = values.positive_int("monthly_capacity_pieces")
    cover_months = Decimal(open_pieces) / order_book_capacity
    return verdict_payload(
        "book_thin"
        if cover_months < 2
        else "book_overfull"
        if cover_months > 6
        else "book_healthy",
        cover_months=v.quantize(cover_months),
        cover_weeks=v.quantize(cover_months * Decimal("4.345")),
        pieces_for_three_months=order_book_capacity * 3,
        gap_to_three_months=order_book_capacity * 3 - open_pieces,
    )


@C("committed_fabric_cents:i open_order_value_cents:i deposit_bp:bp=0")
def fabric_commitment_ratio(values: Values) -> dict[str, object]:
    """Fabric cash committed ahead of buyer deposits, against order value.

    Greige and dyed fabric are paid for months before shipment while
    buyer deposits cover part; the uncovered commitment ratio is the
    working-capital risk if a buyer cancels after dyeing.
    """
    committed = Decimal(values.positive_int("committed_fabric_cents"))
    order_value = Decimal(values.positive_int("open_order_value_cents"))
    deposit = values.bp_frac("deposit_bp")
    deposit_cash = order_value * deposit
    uncovered = max(committed - deposit_cash, Decimal(0))
    return verdict_payload(
        "commitment_exposed" if uncovered > order_value / 4 else "commitment_covered",
        commitment_pct_of_order_value=pct(committed, order_value),
        deposit_cash_cents=ceil(deposit_cash),
        uncovered_commitment_cents=ceil(uncovered),
        uncovered_pct=pct(uncovered, order_value),
    )


COMMERCIAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
