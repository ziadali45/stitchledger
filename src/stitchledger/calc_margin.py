"""Margin, vendor-reject and credit arithmetic split from cash calculators."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C(
    "vendor_rate_cents:i smv_minutes cost_cents_per_minute:i efficiency_bp:bp "
    "transport_cents_per_piece:i=0"
)
def subcontract_vs_inhouse(values: Values) -> dict[str, object]:
    """Subcontract rate against in-house minute cost for one process.

    In-house cost is SMV times cost per minute at stated efficiency;
    the vendor wins only below that, after transport both ways.
    """
    vendor_rate = Decimal(values.positive_int("vendor_rate_cents"))
    smv = values.positive("smv_minutes")
    cpm = Decimal(values.positive_int("cost_cents_per_minute"))
    efficiency_bp = values.bp_frac("efficiency_bp")
    transport = Decimal(values.integer("transport_cents_per_piece"))
    if not 0 < efficiency_bp <= 1 or transport < 0:
        raise unusable("out_of_range", "efficiency must be within 1..10000bp")
    inhouse = smv * cpm / efficiency_bp
    vendor_total = vendor_rate + transport
    return verdict_payload(
        "subcontract" if vendor_total < inhouse else "keep_inhouse",
        inhouse_cents_per_piece=v.quantize(inhouse, "0.01"),
        vendor_total_cents=ceil(vendor_total),
        saving_cents_per_piece=v.quantize(inhouse - vendor_total, "0.01"),
    )


@C("sent:i rejected:i rate_cents_per_piece:i fabric_cents_per_piece:i=0")
def vendor_reject_cost(values: Values) -> dict[str, object]:
    """Effective vendor cost per accepted piece after rejects.

    Rejected pieces still consumed fabric and handling; spreading the
    total spend over accepted pieces shows the true rate.
    """
    sent = values.positive_int("sent")
    rejected = values.integer("rejected")
    vendor_reject_rate = Decimal(values.positive_int("rate_cents_per_piece"))
    fabric_cents = Decimal(values.integer("fabric_cents_per_piece"))
    if not 0 <= rejected < sent or fabric_cents < 0:
        raise unusable("out_of_range", "rejected must be below sent quantity")
    accepted = sent - rejected
    vendor_reject_total = Decimal(accepted) * vendor_reject_rate + Decimal(rejected) * fabric_cents
    return verdict_payload(
        "acceptable" if rejected * 20 <= sent else "rejects_high",
        accepted=accepted,
        reject_rate_pct=pct(Decimal(rejected), Decimal(sent)),
        total_cents=ceil(vendor_reject_total),
        effective_cents_per_accepted=v.quantize(vendor_reject_total / accepted, "0.01"),
    )


@C("avg_monthly_paid_cents:i open_order_cents:i late_payment_bp:bp limit_multiple=2")
def buyer_credit_limit(values: Values) -> dict[str, object]:
    """Credit limit from buyer payment history and order exposure.

    The limit is the lower of a multiple of average monthly payments
    and a share of the open order book, reduced when payments run
    late; one big order cannot inflate its own limit.
    """
    avg_monthly = Decimal(values.positive_int("avg_monthly_paid_cents"))
    open_orders = Decimal(values.positive_int("open_order_cents"))
    late_bp = values.bp_frac("late_payment_bp")
    multiple = values.positive("limit_multiple")
    history_cap = avg_monthly * multiple
    book_cap = open_orders / 2
    base = min(history_cap, book_cap)
    buyer_credit_limit = base * (1 - late_bp)
    return verdict_payload(
        "limit_set",
        history_cap_cents=ceil(history_cap),
        book_cap_cents=ceil(book_cap),
        credit_limit_cents=ceil(buyer_credit_limit),
        binding="payment_history" if history_cap <= book_cap else "order_book",
    )


@C(
    "price_cents:i fabric_cents:i labour_cents:i other_cents:i=0 fabric_rise_bp:bp "
    "efficiency_drop_bp:bp"
)
def profit_sensitivity(values: Values) -> dict[str, object]:
    """Margin sensitivity to fabric price and efficiency moves.

    Fabric and labour are the two costs that move after quoting; the
    table states margin under each adverse move alone and combined,
    so the quote carries its own stress test.
    """
    price = Decimal(values.positive_int("price_cents"))
    fabric = Decimal(values.positive_int("fabric_cents"))
    labour = Decimal(values.positive_int("labour_cents"))
    other = Decimal(values.integer("other_cents"))
    fabric_rise_bp = values.bp_frac("fabric_rise_bp")
    efficiency_drop_bp = values.bp_frac("efficiency_drop_bp")
    if other < 0 or efficiency_drop_bp >= 1:
        raise unusable("out_of_range", "other cost >= 0, efficiency drop < 10000bp")
    base_cost = fabric + labour + other
    fabric_cost = fabric * (1 + fabric_rise_bp) + labour + other
    labour_cost = fabric + labour / (1 - efficiency_drop_bp) + other
    combined = fabric * (1 + fabric_rise_bp) + labour / (1 - efficiency_drop_bp) + other

    def margin_pct(cost: Decimal) -> Decimal:
        return v.quantize((price - cost) / price * 100, "0.01")

    return verdict_payload(
        "resilient" if combined < price else "loss_under_stress",
        base_margin_pct=margin_pct(base_cost),
        fabric_rise_margin_pct=margin_pct(fabric_cost),
        efficiency_drop_margin_pct=margin_pct(labour_cost),
        combined_margin_pct=margin_pct(combined),
    )


@C("price_cents:i variable_cost_cents:i smv_minutes fixed_cost_cents_per_day:i=0")
def contribution_per_minute(values: Values) -> dict[str, object]:
    """Contribution per SMV minute: which orders deserve line time.

    Margin per garment misleads when SMV differs; contribution per
    standard minute ranks orders by what a scarce line minute earns.
    """
    price = Decimal(values.positive_int("price_cents"))
    variable = Decimal(values.positive_int("variable_cost_cents"))
    smv = values.positive("smv_minutes")
    fixed_per_day = Decimal(values.integer("fixed_cost_cents_per_day"))
    if fixed_per_day < 0:
        raise unusable("out_of_range", "fixed cost cannot be negative")
    contribution = price - variable
    per_minute = contribution / smv
    break_even_minutes = ceil(fixed_per_day / per_minute) if per_minute > 0 else None
    return verdict_payload(
        "contributing" if contribution > 0 else "loss_making",
        contribution_cents=ceil(contribution),
        contribution_per_minute_cents=v.quantize(per_minute, "0.01"),
        break_even_minutes_per_day=break_even_minutes,
    )


@C("actual_pieces:i break_even_pieces:i price_cents:i")
def margin_of_safety(values: Values) -> dict[str, object]:
    """How far sales can fall before the factory breaks even.

    Margin of safety in pieces and percent turns break-even from a
    point into a buffer merchandising can watch order by order.
    """
    actual = values.positive_int("actual_pieces")
    break_even = values.positive_int("break_even_pieces")
    price = Decimal(values.positive_int("price_cents"))
    buffer = actual - break_even
    return verdict_payload(
        "safe" if buffer > 0 else "below_break_even",
        buffer_pieces=buffer,
        buffer_pct=pct(Decimal(buffer), Decimal(actual)),
        buffer_revenue_cents=ceil(Decimal(buffer) * price),
    )


MARGIN_CALCS: tuple[Calc, ...] = C.calcs
