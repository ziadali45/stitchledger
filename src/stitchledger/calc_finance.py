"""Costing arithmetic in exact cents and Decimal quantities."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, d, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("finance")


def _cents(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def garment_cost(values: Values) -> dict[str, object]:
    """Full FOB cost per garment from fabric, trims, labour and overhead."""
    fabric = d(values, "consumption_m") * Decimal(i(values, "fabric_price_cents_per_m"))
    fabric *= 1 + Decimal(i(values, "wastage_bp")) / 10_000
    trims = Decimal(i(values, "trims_cents"))
    labour = d(values, "smv_minutes") * Decimal(i(values, "labour_rate_cents_per_minute"))
    subtotal = fabric + trims + labour
    overhead = subtotal * Decimal(i(values, "overhead_bp")) / 10_000
    total = subtotal + overhead
    return {
        "fabric_cents": _cents(fabric),
        "trims_cents": int(trims),
        "labour_cents": _cents(labour),
        "overhead_cents": _cents(overhead),
        "total_cost_cents": _cents(total),
        "total_cost_usd": v.format_money(_cents(total)),
        "fabric_share_pct": pct(fabric, total) if total else Decimal(0),
    }


def cmt_vs_fob(values: Values) -> dict[str, object]:
    """Compare CMT charge against full-package margin on the same order."""
    qty = Decimal(i(values, "quantity"))
    cmt = Decimal(i(values, "cmt_cents")) * qty
    fob_revenue = Decimal(i(values, "fob_price_cents")) * qty
    fob_cost = Decimal(i(values, "fob_cost_cents")) * qty
    return {
        "cmt_revenue_cents": int(cmt),
        "fob_revenue_cents": int(fob_revenue),
        "fob_margin_cents": int(fob_revenue - fob_cost),
        "fob_margin_pct": pct(fob_revenue - fob_cost, fob_revenue) if fob_revenue else Decimal(0),
        "better": "fob" if fob_revenue - fob_cost > cmt else "cmt",
    }


def margin(values: Values) -> dict[str, object]:
    """Margin and markup percent."""
    price = Decimal(positive_int(values, "price_cents"))
    cost = Decimal(i(values, "cost_cents"))
    return {
        "margin_cents": int(price - cost),
        "margin_pct": pct(price - cost, price),
        "markup_pct": pct(price - cost, cost) if cost else Decimal(0),
    }


def target_price(values: Values) -> dict[str, object]:
    """Price needed for a target margin on known cost."""
    cost = Decimal(i(values, "cost_cents"))
    target_bp = Decimal(i(values, "target_margin_bp"))
    if target_bp >= 10_000:
        raise unusable("out_of_range", "target margin must be below 100 percent")
    price = cost / (1 - target_bp / 10_000)
    return {"price_cents": _cents(price), "price_usd": v.format_money(_cents(price))}


def break_even(values: Values) -> dict[str, object]:
    """Pieces to cover fixed cost."""
    fixed = Decimal(i(values, "fixed_cost_cents"))
    contribution = Decimal(i(values, "price_cents") - i(values, "variable_cost_cents"))
    if contribution <= 0:
        raise unusable("no_contribution", "price must exceed variable cost per garment")
    qty = fixed / contribution
    return {
        "break_even_pieces": int(qty.to_integral_value(rounding=ROUND_CEILING)),
        "contribution_cents": int(contribution),
    }


def cost_per_minute(values: Values) -> dict[str, object]:
    """Factory cost of one standard minute from monthly overhead and output."""
    monthly = Decimal(i(values, "monthly_cost_cents"))
    minutes = positive(values, "earned_minutes_month")
    rate = monthly / minutes
    return {
        "cents_per_minute": v.quantize(rate, "0.0001"),
        "usd_per_minute": v.quantize(rate / 100, "0.0001"),
    }


def late_penalty(values: Values) -> dict[str, object]:
    """Buyer late-delivery penalty: basis points of order value per week."""
    order_value = Decimal(i(values, "order_value_cents"))
    weeks = d(values, "weeks_late")
    penalty = order_value * Decimal(i(values, "penalty_bp_per_week")) / 10_000 * weeks
    cap = order_value * Decimal(i(values, "cap_bp")) / 10_000
    charged = min(penalty, cap) if cap else penalty
    return {
        "penalty_cents": _cents(charged),
        "penalty_usd": v.format_money(_cents(charged)),
        "capped": bool(cap and penalty > cap),
    }


def invoice_discount(values: Values) -> dict[str, object]:
    """Early-payment discount versus waiting for full terms."""
    amount = Decimal(i(values, "amount_cents"))
    discount = amount * Decimal(i(values, "discount_bp")) / 10_000
    days_early = i(values, "days_early")
    annualised = (
        (discount / (amount - discount) * 365 / days_early * 100)
        if days_early and amount > discount
        else Decimal(0)
    )
    return {
        "discount_cents": _cents(discount),
        "pay_now_cents": int(amount - _cents(discount)),
        "annualised_rate_pct": v.quantize(annualised),
    }


def lc_charges(values: Values) -> dict[str, object]:
    """Letter-of-credit bank charges: percentage plus fixed fees."""
    amount = Decimal(i(values, "amount_cents"))
    pct_charge = amount * Decimal(i(values, "charge_bp")) / 10_000
    total = pct_charge + Decimal(i(values, "fixed_fee_cents"))
    return {
        "percentage_charge_cents": _cents(pct_charge),
        "total_charges_cents": _cents(total),
        "net_received_cents": int(amount - _cents(total)),
    }


def currency_convert(values: Values) -> dict[str, object]:
    """Convert cents at an exact declared rate, refusing silent rounding loss."""
    amount = Decimal(i(values, "amount_cents"))
    rate = positive(values, "rate")
    converted = amount * rate
    return {
        "converted_cents": _cents(converted),
        "exact_cents": v.quantize(converted, "0.0001"),
        "rounding_cents": v.quantize(Decimal(_cents(converted)) - converted, "0.0001"),
    }


def cost_variance(values: Values) -> dict[str, object]:
    """Actual versus standard cost split into price and usage variance."""
    std_qty, act_qty = d(values, "standard_qty"), d(values, "actual_qty")
    std_price = Decimal(i(values, "standard_price_cents"))
    act_price = Decimal(i(values, "actual_price_cents"))
    price_var = (act_price - std_price) * act_qty
    usage_var = (act_qty - std_qty) * std_price
    return {
        "price_variance_cents": _cents(price_var),
        "usage_variance_cents": _cents(usage_var),
        "total_variance_cents": _cents(price_var + usage_var),
        "verdict": "adverse" if price_var + usage_var > 0 else "favourable",
    }


def working_capital(values: Values) -> dict[str, object]:
    """Cash tied up between paying for fabric and buyer payment."""
    fabric_days = i(values, "fabric_paid_days_before_shipment")
    terms = i(values, "buyer_terms_days")
    order_value = Decimal(i(values, "order_value_cents"))
    annual_bp = Decimal(i(values, "annual_rate_bp")) / 10_000
    days = fabric_days + terms
    finance = order_value * annual_bp * Decimal(days) / 365
    return {
        "cash_cycle_days": days,
        "finance_cost_cents": _cents(finance),
        "finance_cost_pct": pct(finance, order_value) if order_value else Decimal(0),
    }


def milestone_split(values: Values) -> dict[str, object]:
    """Split an order value into deposit/production/shipment milestones."""
    total = i(values, "order_value_cents")
    deposit_bp, production_bp = i(values, "deposit_bp"), i(values, "production_bp")
    if deposit_bp + production_bp > 10_000:
        raise unusable("out_of_range", "milestone shares exceed 100 percent")
    deposit = total * deposit_bp // 10_000
    production = total * production_bp // 10_000
    return {
        "deposit_cents": deposit,
        "production_cents": production,
        "shipment_cents": total - deposit - production,
    }


def overhead_absorption(values: Values) -> dict[str, object]:
    """Overhead absorbed per garment at planned versus actual output."""
    overhead = Decimal(i(values, "monthly_overhead_cents"))
    planned = Decimal(i(values, "planned_pieces"))
    actual = Decimal(i(values, "actual_pieces"))
    if planned <= 0 or actual <= 0:
        raise unusable("out_of_range", "planned and actual pieces must be positive")
    return {
        "planned_cents_each": _cents(overhead / planned),
        "actual_cents_each": _cents(overhead / actual),
        "under_absorbed_cents": _cents(overhead - overhead / planned * actual),
    }


def quote_price(values: Values) -> dict[str, object]:
    """Quote price from cost with margin on price and agent commission."""
    cost = Decimal(i(values, "cost_cents"))
    margin_bp = Decimal(i(values, "margin_bp"))
    commission_bp = Decimal(i(values, "commission_bp"))
    if margin_bp + commission_bp >= 10000:
        raise unusable("out_of_range", "margin plus commission must stay below 100%")
    price = cost / (1 - (margin_bp + commission_bp) / 10000)
    price_cents = _cents(price)
    return {
        "cost_cents": int(cost),
        "price_cents": price_cents,
        "price_usd": v.format_money(price_cents),
        "margin_cents": _cents(price * margin_bp / 10000),
        "commission_cents": _cents(price * commission_bp / 10000),
    }


def payment_terms_cost(values: Values) -> dict[str, object]:
    """Financing cost of buyer payment terms at an annual rate."""
    amount = Decimal(i(values, "amount_cents"))
    days = i(values, "terms_days")
    rate_bp = Decimal(i(values, "annual_rate_bp"))
    cost = amount * rate_bp / 10000 * Decimal(days) / Decimal(365)
    return {
        "amount_cents": int(amount),
        "terms_days": days,
        "financing_cost_cents": _cents(cost),
        "effective_price_cents": int(amount) - _cents(cost),
        "cost_pct": pct(cost, amount) if amount else Decimal(0),
    }


def freight_per_garment(values: Values) -> dict[str, object]:
    """Container freight spread over packed pieces, with fill check."""
    container = Decimal(i(values, "container_cost_cents"))
    pieces = i(values, "pieces")
    capacity = i(values, "capacity_pieces")
    if pieces <= 0 or capacity <= 0 or pieces > capacity:
        raise unusable("out_of_range", "pieces must be positive and within container capacity")
    per_piece = container / pieces
    full = container / capacity
    return {
        "freight_per_garment_cents": v.quantize(per_piece, "0.01"),
        "at_full_load_cents": v.quantize(full, "0.01"),
        "fill_pct": pct(Decimal(pieces), Decimal(capacity)),
        "wasted_freight_cents": _cents(container - full * pieces),
    }


def factoring_cost(values: Values) -> dict[str, object]:
    """Cost of factoring an invoice: advance, fee and interest.

    The factor advances a share of face value now, charges a flat fee
    on the invoice and interest on the advance for the days until the
    buyer pays (360-day year). Net received now is what planning can
    spend; total cost is what the acceleration actually costs.
    """
    amount = Decimal(positive_int(values, "invoice_cents"))
    advance_bp = Decimal(i(values, "advance_bp"))
    fee_bp = Decimal(i(values, "fee_bp"))
    rate_bp = Decimal(i(values, "annual_rate_bp"))
    days = i(values, "days")
    advance = amount * advance_bp / 10_000
    fee = amount * fee_bp / 10_000
    interest = advance * rate_bp / 10_000 * Decimal(days) / 360
    total_cost = fee + interest
    return {
        "advance_cents": _cents(advance),
        "fee_cents": _cents(fee),
        "interest_cents": _cents(interest),
        "total_cost_cents": _cents(total_cost),
        "net_received_now_cents": _cents(advance - fee),
        "reserve_released_later_cents": _cents(amount - advance - interest),
        "cost_pct_of_invoice": pct(total_cost, amount),
    }


def duty_drawback(values: Values) -> dict[str, object]:
    """Import duty refunded on exported garments, net duty retained.

    Drawback schemes refund a stated share of duty paid on imported
    fabric once the garments ship; the retained share is a real cost
    per garment that belongs in the FOB price.
    """
    duty_paid = Decimal(i(values, "duty_paid_cents"))
    drawback_bp = Decimal(i(values, "drawback_bp"))
    pieces = positive_int(values, "pieces")
    refund = duty_paid * drawback_bp / 10_000
    retained = duty_paid - refund
    return {
        "refund_cents": _cents(refund),
        "retained_duty_cents": _cents(retained),
        "refund_per_garment_cents": v.quantize(refund / pieces, "0.01"),
        "retained_per_garment_cents": v.quantize(retained / pieces, "0.01"),
    }


def price_escalation(values: Values) -> dict[str, object]:
    """Repeat-order price after fabric and labour inflation.

    Only the fabric and labour shares of the base price escalate, each
    at its own rate; the remainder (overhead, margin) stays put, so
    the blended increase is the share-weighted inflation.
    """
    base = Decimal(positive_int(values, "base_price_cents"))
    fabric_share = Decimal(i(values, "fabric_share_bp"))
    fabric_inflation = Decimal(i(values, "fabric_inflation_bp"))
    labour_share = Decimal(i(values, "labour_share_bp"))
    labour_inflation = Decimal(i(values, "labour_inflation_bp"))
    if fabric_share + labour_share > 10_000:
        raise unusable(
            "out_of_range", "fabric and labour shares cannot exceed 100 percent of price"
        )
    increase_bp = (fabric_share * fabric_inflation + labour_share * labour_inflation) / 10_000
    new_price = base * (1 + increase_bp / 10_000)
    return {
        "blended_increase_bp": v.quantize(increase_bp, "0.01"),
        "increase_cents": _cents(new_price - base),
        "new_price_cents": _cents(new_price),
        "new_price_usd": v.format_money(_cents(new_price)),
    }


def lc_discount(values: Values) -> dict[str, object]:
    """Proceeds from discounting a letter-of-credit amount early."""
    amount = Decimal(positive_int(values, "amount_cents"))
    days = Decimal(positive_int(values, "days"))
    rate = Decimal(i(values, "annual_rate_bp")) / 10_000
    fee = Decimal(i(values, "fee_cents"))
    if rate < 0 or fee < 0:
        raise unusable("out_of_range", "rate and fee cannot be negative")
    discount = amount * rate * days / 365
    proceeds = amount - discount - fee
    if proceeds <= 0:
        raise unusable(
            "out_of_range", "discount and fee consume the LC amount", field="amount_cents"
        )
    return {
        "discount_cents": int(v.quantize(discount, "1")),
        "fee_cents": int(fee),
        "proceeds_cents": int(v.quantize(proceeds, "1")),
        "effective_cost_pct": pct(discount + fee, amount),
    }


def freight_break_even(values: Values) -> dict[str, object]:
    """Air freight premium against late-delivery penalty exposure."""
    pieces = Decimal(positive_int(values, "pieces"))
    air = Decimal(i(values, "air_cents_per_garment"))
    sea = Decimal(i(values, "sea_cents_per_garment"))
    delay_days = Decimal(i(values, "delay_days"))
    penalty_bp = Decimal(i(values, "penalty_bp_per_week")) / 10_000
    order_value = Decimal(positive_int(values, "order_value_cents"))
    if min(air, sea, delay_days, penalty_bp) < 0:
        raise unusable("out_of_range", "freight, delay and penalty cannot be negative")
    premium = (air - sea) * pieces
    penalty = order_value * penalty_bp * delay_days / 7
    return {
        "air_premium_cents": int(v.quantize(premium, "1")),
        "penalty_exposure_cents": int(v.quantize(penalty, "1")),
        "saving_if_air_cents": int(v.quantize(penalty - premium, "1")),
        "verdict": "air_cheaper" if premium < penalty else "sea_cheaper",
    }


FINANCE_CALCS: tuple[Calc, ...] = (
    C(
        "garment-cost",
        (
            "consumption_m",
            ("fabric_price_cents_per_m", "int"),
            ("wastage_bp", "bp", "300"),
            ("trims_cents", "int"),
            "smv_minutes",
            ("labour_rate_cents_per_minute", "int"),
            ("overhead_bp", "bp", "1000"),
        ),
        garment_cost,
    ),
    C(
        "cmt-vs-fob",
        (
            ("quantity", "int"),
            ("cmt_cents", "int"),
            ("fob_price_cents", "int"),
            ("fob_cost_cents", "int"),
        ),
        cmt_vs_fob,
    ),
    C("margin", (("price_cents", "int"), ("cost_cents", "int")), margin),
    C("target-price", (("cost_cents", "int"), ("target_margin_bp", "bp")), target_price),
    C(
        "break-even",
        (("fixed_cost_cents", "int"), ("price_cents", "int"), ("variable_cost_cents", "int")),
        break_even,
    ),
    C("cost-per-minute", (("monthly_cost_cents", "int"), "earned_minutes_month"), cost_per_minute),
    C(
        "late-penalty",
        (
            ("order_value_cents", "int"),
            "weeks_late",
            ("penalty_bp_per_week", "bp"),
            ("cap_bp", "bp", "0"),
        ),
        late_penalty,
    ),
    C(
        "invoice-discount",
        (("amount_cents", "int"), ("discount_bp", "bp"), ("days_early", "int")),
        invoice_discount,
    ),
    C(
        "lc-charges",
        (("amount_cents", "int"), ("charge_bp", "bp"), ("fixed_fee_cents", "int", "0")),
        lc_charges,
    ),
    C("currency-convert", (("amount_cents", "int"), "rate"), currency_convert),
    C(
        "cost-variance",
        (
            "standard_qty",
            "actual_qty",
            ("standard_price_cents", "int"),
            ("actual_price_cents", "int"),
        ),
        cost_variance,
    ),
    C(
        "working-capital",
        (
            ("fabric_paid_days_before_shipment", "int"),
            ("buyer_terms_days", "int"),
            ("order_value_cents", "int"),
            ("annual_rate_bp", "bp"),
        ),
        working_capital,
    ),
    C(
        "milestone-split",
        (("order_value_cents", "int"), ("deposit_bp", "bp"), ("production_bp", "bp")),
        milestone_split,
    ),
    C(
        "overhead-absorption",
        (("monthly_overhead_cents", "int"), ("planned_pieces", "int"), ("actual_pieces", "int")),
        overhead_absorption,
    ),
    C(
        "quote-price",
        (("cost_cents", "int"), ("margin_bp", "bp"), ("commission_bp", "bp", "0")),
        quote_price,
    ),
    C(
        "payment-terms-cost",
        (("amount_cents", "int"), ("terms_days", "int"), ("annual_rate_bp", "bp")),
        payment_terms_cost,
    ),
    C(
        "freight-per-garment",
        (("container_cost_cents", "int"), ("pieces", "int"), ("capacity_pieces", "int")),
        freight_per_garment,
    ),
    C(
        "factoring-cost",
        (
            ("invoice_cents", "money"),
            ("advance_bp", "bp", "8000"),
            ("fee_bp", "bp"),
            ("annual_rate_bp", "bp"),
            ("days", "int"),
        ),
        factoring_cost,
    ),
    C(
        "duty-drawback",
        (("duty_paid_cents", "money"), ("drawback_bp", "bp"), ("pieces", "int")),
        duty_drawback,
    ),
    C(
        "price-escalation",
        (
            ("base_price_cents", "money"),
            ("fabric_share_bp", "bp"),
            ("fabric_inflation_bp", "bp"),
            ("labour_share_bp", "bp"),
            ("labour_inflation_bp", "bp"),
        ),
        price_escalation,
    ),
    C(
        "lc-discount",
        (
            ("amount_cents", "money"),
            ("days", "int"),
            ("annual_rate_bp", "bp"),
            ("fee_cents", "money", "0"),
        ),
        lc_discount,
    ),
    C(
        "freight-break-even",
        (
            ("pieces", "int"),
            ("air_cents_per_garment", "int"),
            ("sea_cents_per_garment", "int"),
            ("delay_days", "int"),
            ("penalty_bp_per_week", "bp"),
            ("order_value_cents", "money"),
        ),
        freight_break_even,
    ),
)
