"""Trade finance arithmetic: freight, factoring, drawback and escalation."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C(
    "pieces:i air_cents_per_garment:i sea_cents_per_garment:i delay_days:i "
    "penalty_bp_per_week:bp order_value_cents:m"
)
def freight_break_even(values: Values) -> CalcResult:
    """Air freight premium against late-delivery penalty exposure."""
    freight_break_pieces = Decimal(values.positive_int("pieces"))
    air = Decimal(values.integer("air_cents_per_garment"))
    sea = Decimal(values.integer("sea_cents_per_garment"))
    delay_days = Decimal(values.integer("delay_days"))
    penalty_bp = values.bp_frac("penalty_bp_per_week")
    order_value = Decimal(values.positive_int("order_value_cents"))
    if min(air, sea, delay_days, penalty_bp) < 0:
        raise out_of_range("freight, delay and penalty cannot be negative")
    premium = (air - sea) * freight_break_pieces
    penalty = order_value * penalty_bp * delay_days / 7
    return "air_cheaper" if premium < penalty else "sea_cheaper", {
        "air_premium_cents": int(v.quantize(premium, "1")),
        "penalty_exposure_cents": int(v.quantize(penalty, "1")),
        "saving_if_air_cents": int(v.quantize(penalty - premium, "1")),
    }


C.models(
    "freight-per-garment|container_cost_cents:i pieces:i capacity_pieces:i|"
    "container:integer+dec:container_cost_cents,freight_per_pieces:integer:pieces,"
    "freight_per_capacity:integer:capacity_pieces|!2:out_of_range:pieces must be positive and "
    "within container capacity::freight_per_pieces <= 0 or freight_per_capacity <= 0 or "
    "freight_per_pieces > freight_per_capacity;per_piece=container / freight_per_pieces;"
    "full=container / freight_per_capacity|-|freight_per_garment_cents=v.quantize(per_piece, "
    "'0.01');at_full_load_cents=v.quantize(full, '0.01');"
    "fill_pct=pct(Decimal(freight_per_pieces), Decimal(freight_per_capacity));"
    "wasted_freight_cents=ceil(container - full * freight_per_pieces)|Container freight spread "
    "over packed pieces, with fill check..",
    "factoring-cost|invoice_cents:m advance_bp:bp=8000 fee_bp:bp annual_rate_bp:bp days:i|"
    "factoring_cost_amount:positive_int+dec:invoice_cents,advance_bp:integer+dec:advance_bp,"
    "fee_bp:integer+dec:fee_bp,rate_bp:integer+dec:annual_rate_bp,"
    "factoring_cost_days:integer:days|advance=factoring_cost_amount * advance_bp / 10000;"
    "fee=factoring_cost_amount * fee_bp / 10000;interest=advance * rate_bp / 10000 * "
    "Decimal(factoring_cost_days) / 360;total_cost=fee + interest|-|"
    "advance_cents=ceil(advance);fee_cents=ceil(fee);interest_cents=ceil(interest);"
    "total_cost_cents=ceil(total_cost);net_received_now_cents=ceil(advance - fee);"
    "reserve_released_later_cents=ceil(factoring_cost_amount - advance - interest);"
    "cost_pct_of_invoice=pct(total_cost, factoring_cost_amount)|Cost of factoring an invoice: "
    "advance, fee and interest.~The factor advances a share of face value now, charges a flat "
    "fee on the invoice and interest on the advance for the days until the buyer pays (360-day "
    "year). Net received now is what planning can spend, total cost is what the acceleration "
    "actually costs.",
    "duty-drawback|duty_paid_cents:m drawback_bp:bp pieces:i|"
    "duty_paid:integer+dec:duty_paid_cents,drawback_bp:integer+dec:drawback_bp,"
    "duty_drawback_pieces:positive_int:pieces|refund=duty_paid * drawback_bp / 10000;"
    "retained=duty_paid - refund|-|refund_cents=ceil(refund);"
    "retained_duty_cents=ceil(retained);refund_per_garment_cents=v.quantize(refund / "
    "duty_drawback_pieces, '0.01');retained_per_garment_cents=v.quantize(retained / "
    "duty_drawback_pieces, '0.01')|Import duty refunded on exported garments, net duty "
    "retained.~Drawback schemes refund a stated share of duty paid on imported fabric once the "
    "garments ship, the retained share is a real cost per garment that belongs in the FOB "
    "price.",
    "price-escalation|base_price_cents:m fabric_share_bp:bp fabric_inflation_bp:bp "
    "labour_share_bp:bp labour_inflation_bp:bp|base:positive_int+dec:base_price_cents,"
    "fabric_share:integer+dec:fabric_share_bp,fabric_inflation:integer+dec:fabric_inflation_bp,"
    "labour_share:integer+dec:labour_share_bp,labour_inflation:integer+dec:labour_inflation_bp|"
    "!2:out_of_range:fabric and labour shares cannot exceed 100 percent of price::fabric_share "
    "+ labour_share > 10000;increase_bp=(fabric_share * fabric_inflation + labour_share * "
    "labour_inflation) / 10000;new_price=base * (1 + increase_bp / 10000)|-|"
    "blended_increase_bp=v.quantize(increase_bp, '0.01');increase_cents=ceil(new_price - base);"
    "new_price_cents=ceil(new_price);new_price_usd=v.format_money(ceil(new_price))|"
    "Repeat-order price after fabric and labour inflation.~Only the fabric and labour shares "
    "of the base price escalate, each at its own rate, the remainder (overhead, margin) stays "
    "put, so the blended increase is the share-weighted inflation.",
    "lc-discount|amount_cents:m days:i annual_rate_bp:bp fee_cents:m=0|"
    "lc_discount_amount:positive_int+dec:amount_cents,lc_discount_days:positive_int+dec:days,"
    "lc_discount_rate:bp_frac:annual_rate_bp,fee:integer+dec:fee_cents|!2:out_of_range:rate "
    "and fee cannot be negative::lc_discount_rate < 0 or fee < 0;discount=lc_discount_amount * "
    "lc_discount_rate * lc_discount_days / 365;proceeds=lc_discount_amount - discount - fee;"
    "!2:out_of_range:discount and fee consume the LC amount:amount_cents:proceeds <= 0|-|"
    "discount_cents=int(v.quantize(discount, '1'));fee_cents=int(fee);"
    "proceeds_cents=int(v.quantize(proceeds, '1'));effective_cost_pct=pct(discount + fee, "
    "lc_discount_amount)|Proceeds from discounting a letter-of-credit amount early..",
)

TRADE_CALCS: tuple[Calc, ...] = C.calcs
