"""Trade finance arithmetic: freight, factoring, drawback and escalation."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, i, pct, positive_int
from stitchledger.errors import unusable

C = grouped("finance")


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
        "wasted_freight_cents": ceil(container - full * pieces),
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
        "advance_cents": ceil(advance),
        "fee_cents": ceil(fee),
        "interest_cents": ceil(interest),
        "total_cost_cents": ceil(total_cost),
        "net_received_now_cents": ceil(advance - fee),
        "reserve_released_later_cents": ceil(amount - advance - interest),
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
        "refund_cents": ceil(refund),
        "retained_duty_cents": ceil(retained),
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
        "increase_cents": ceil(new_price - base),
        "new_price_cents": ceil(new_price),
        "new_price_usd": v.format_money(ceil(new_price)),
    }


def lc_discount(values: Values) -> dict[str, object]:
    """Proceeds from discounting a letter-of-credit amount early."""
    amount = Decimal(positive_int(values, "amount_cents"))
    days = Decimal(positive_int(values, "days"))
    rate = bp_frac(values, "annual_rate_bp")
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
    penalty_bp = bp_frac(values, "penalty_bp_per_week")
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


TRADE_CALCS: tuple[Calc, ...] = (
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
