"""Trade finance arithmetic: freight, factoring, drawback and escalation."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("container_cost_cents:i pieces:i capacity_pieces:i")
def freight_per_garment(values: Values) -> dict[str, object]:
    """Container freight spread over packed pieces, with fill check."""
    container = Decimal(values.integer("container_cost_cents"))
    freight_per_pieces = values.integer("pieces")
    freight_per_capacity = values.integer("capacity_pieces")
    if (
        freight_per_pieces <= 0
        or freight_per_capacity <= 0
        or freight_per_pieces > freight_per_capacity
    ):
        raise unusable("out_of_range", "pieces must be positive and within container capacity")
    per_piece = container / freight_per_pieces
    full = container / freight_per_capacity
    return {
        "freight_per_garment_cents": v.quantize(per_piece, "0.01"),
        "at_full_load_cents": v.quantize(full, "0.01"),
        "fill_pct": pct(Decimal(freight_per_pieces), Decimal(freight_per_capacity)),
        "wasted_freight_cents": ceil(container - full * freight_per_pieces),
    }


@C("invoice_cents:m advance_bp:bp=8000 fee_bp:bp annual_rate_bp:bp days:i")
def factoring_cost(values: Values) -> dict[str, object]:
    """Cost of factoring an invoice: advance, fee and interest.

    The factor advances a share of face value now, charges a flat fee
    on the invoice and interest on the advance for the days until the
    buyer pays (360-day year). Net received now is what planning can
    spend; total cost is what the acceleration actually costs.
    """
    factoring_cost_amount = Decimal(values.positive_int("invoice_cents"))
    advance_bp = Decimal(values.integer("advance_bp"))
    fee_bp = Decimal(values.integer("fee_bp"))
    rate_bp = Decimal(values.integer("annual_rate_bp"))
    factoring_cost_days = values.integer("days")
    advance = factoring_cost_amount * advance_bp / 10_000
    fee = factoring_cost_amount * fee_bp / 10_000
    interest = advance * rate_bp / 10_000 * Decimal(factoring_cost_days) / 360
    total_cost = fee + interest
    return {
        "advance_cents": ceil(advance),
        "fee_cents": ceil(fee),
        "interest_cents": ceil(interest),
        "total_cost_cents": ceil(total_cost),
        "net_received_now_cents": ceil(advance - fee),
        "reserve_released_later_cents": ceil(factoring_cost_amount - advance - interest),
        "cost_pct_of_invoice": pct(total_cost, factoring_cost_amount),
    }


@C("duty_paid_cents:m drawback_bp:bp pieces:i")
def duty_drawback(values: Values) -> dict[str, object]:
    """Import duty refunded on exported garments, net duty retained.

    Drawback schemes refund a stated share of duty paid on imported
    fabric once the garments ship; the retained share is a real cost
    per garment that belongs in the FOB price.
    """
    duty_paid = Decimal(values.integer("duty_paid_cents"))
    drawback_bp = Decimal(values.integer("drawback_bp"))
    duty_drawback_pieces = values.positive_int("pieces")
    refund = duty_paid * drawback_bp / 10_000
    retained = duty_paid - refund
    return {
        "refund_cents": ceil(refund),
        "retained_duty_cents": ceil(retained),
        "refund_per_garment_cents": v.quantize(refund / duty_drawback_pieces, "0.01"),
        "retained_per_garment_cents": v.quantize(retained / duty_drawback_pieces, "0.01"),
    }


@C(
    "base_price_cents:m fabric_share_bp:bp fabric_inflation_bp:bp labour_share_bp:bp "
    "labour_inflation_bp:bp"
)
def price_escalation(values: Values) -> dict[str, object]:
    """Repeat-order price after fabric and labour inflation.

    Only the fabric and labour shares of the base price escalate, each
    at its own rate; the remainder (overhead, margin) stays put, so
    the blended increase is the share-weighted inflation.
    """
    base = Decimal(values.positive_int("base_price_cents"))
    fabric_share = Decimal(values.integer("fabric_share_bp"))
    fabric_inflation = Decimal(values.integer("fabric_inflation_bp"))
    labour_share = Decimal(values.integer("labour_share_bp"))
    labour_inflation = Decimal(values.integer("labour_inflation_bp"))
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


@C("amount_cents:m days:i annual_rate_bp:bp fee_cents:m=0")
def lc_discount(values: Values) -> dict[str, object]:
    """Proceeds from discounting a letter-of-credit amount early."""
    lc_discount_amount = Decimal(values.positive_int("amount_cents"))
    lc_discount_days = Decimal(values.positive_int("days"))
    lc_discount_rate = values.bp_frac("annual_rate_bp")
    fee = Decimal(values.integer("fee_cents"))
    if lc_discount_rate < 0 or fee < 0:
        raise unusable("out_of_range", "rate and fee cannot be negative")
    discount = lc_discount_amount * lc_discount_rate * lc_discount_days / 365
    proceeds = lc_discount_amount - discount - fee
    if proceeds <= 0:
        raise unusable(
            "out_of_range", "discount and fee consume the LC amount", field="amount_cents"
        )
    return {
        "discount_cents": int(v.quantize(discount, "1")),
        "fee_cents": int(fee),
        "proceeds_cents": int(v.quantize(proceeds, "1")),
        "effective_cost_pct": pct(discount + fee, lc_discount_amount),
    }


@C(
    "pieces:i air_cents_per_garment:i sea_cents_per_garment:i delay_days:i "
    "penalty_bp_per_week:bp order_value_cents:m"
)
def freight_break_even(values: Values) -> dict[str, object]:
    """Air freight premium against late-delivery penalty exposure."""
    freight_break_pieces = Decimal(values.positive_int("pieces"))
    air = Decimal(values.integer("air_cents_per_garment"))
    sea = Decimal(values.integer("sea_cents_per_garment"))
    delay_days = Decimal(values.integer("delay_days"))
    penalty_bp = values.bp_frac("penalty_bp_per_week")
    order_value = Decimal(values.positive_int("order_value_cents"))
    if min(air, sea, delay_days, penalty_bp) < 0:
        raise unusable("out_of_range", "freight, delay and penalty cannot be negative")
    premium = (air - sea) * freight_break_pieces
    penalty = order_value * penalty_bp * delay_days / 7
    return verdict_payload(
        "air_cheaper" if premium < penalty else "sea_cheaper",
        air_premium_cents=int(v.quantize(premium, "1")),
        penalty_exposure_cents=int(v.quantize(penalty, "1")),
        saving_if_air_cents=int(v.quantize(penalty - premium, "1")),
    )


TRADE_CALCS: tuple[Calc, ...] = C.calcs
