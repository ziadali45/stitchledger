"""Channel and development recovery arithmetic: sample and development cost recovery, tech-
pack change cost, price-point ladders, promotional lift, returns erosion, wholesale
against direct margin, and licence royalty. Money is integer cents."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("samples:i sample_cost_cents:i order_quantity:i max_uplift_cents:i=50")
def sample_cost_recovery(values: Values) -> dict[str, object]:
    """Sample cost spread over the order it was made to win.

    Samples are development the buyer rarely pays for directly. The
    per-garment uplift needed to recover them is small on a bulk
    order and punitive on a trial quantity; the stated ceiling
    names which.
    """
    samples = values.positive_int("samples")
    sample_cost = values.positive_int("sample_cost_cents")
    quantity = values.positive_int("order_quantity")
    ceiling = values.positive_int("max_uplift_cents")
    total = samples * sample_cost
    uplift = Decimal(total) / quantity
    return verdict_payload(
        "recoverable" if uplift <= ceiling else "sample_heavy",
        total_sample_cents=total,
        uplift_per_garment_cents=v.quantize(uplift),
        uplift_ceiled_cents=ceil(uplift),
        samples_per_thousand_units=v.quantize(Decimal(samples * 1000) / quantity),
    )


@C("development_cents:i expected_units:i styles:i contribution_cents:i")
def development_amortisation(values: Values) -> dict[str, object]:
    """Development cost per unit and the volume that earns it back.

    Pattern, grading, fit rounds and tech packs are spent before the
    first bulk unit. Break-even units at the stated contribution
    say whether expected volume carries the spend or subsidises it.
    """
    development = values.positive_int("development_cents")
    expected = values.positive_int("expected_units")
    styles = values.positive_int("styles")
    contribution = values.positive_int("contribution_cents")
    break_even = ceil(Decimal(development) / contribution)
    return verdict_payload(
        "covered" if expected >= break_even else "shortfall",
        development_per_unit_cents=v.quantize(Decimal(development) / expected),
        development_per_style_cents=v.quantize(Decimal(development) / styles),
        break_even_units=break_even,
        shortfall_units=max(break_even - expected, 0),
        coverage_pct=pct(Decimal(expected), Decimal(break_even)),
    )


@C(
    "changes:i hours_per_change rate_cents_per_hour:i delay_days:i "
    "daily_overhead_cents:i order_value_cents:i"
)
def tech_pack_change_cost(values: Values) -> dict[str, object]:
    """Cost of late tech-pack changes: labour plus delay overhead.

    A change after bulk fabric is booked costs pattern-room hours
    and calendar. Both legs are priced, and the total is set against
    order value so a material change is visible before it is agreed
    as a favour.
    """
    changes = values.positive_int("changes")
    hours = values.positive("hours_per_change")
    rate = values.positive_int("rate_cents_per_hour")
    delay_days = values.integer("delay_days")
    overhead = values.integer("daily_overhead_cents")
    order_value = values.positive_int("order_value_cents")
    if delay_days < 0 or overhead < 0:
        raise out_of_range("delay_days and daily_overhead_cents must not be negative")
    labour = ceil(Decimal(changes) * hours * rate)
    delay = delay_days * overhead
    total = labour + delay
    share = pct(Decimal(total), Decimal(order_value))
    return verdict_payload(
        "material_change" if share > 2 else "absorbable",
        labour_cents=labour,
        delay_cents=delay,
        total_change_cents=total,
        share_of_order_pct=share,
        cost_per_change_cents=v.quantize(Decimal(total) / changes),
    )


@C("cost_cents:i target_margin_bp:bp=4000 price_step_cents:i=100 max_price_cents:i=0")
def price_point_ladder(values: Values) -> dict[str, object]:
    """Price-point ladder: exact margin price ceiled to a ticket step.

    Retail prices live on ladder points, not on exact margin
    arithmetic. Ceiling to the step protects the target margin; the
    uplift and realised margin state what the ladder point gives
    back, and a stated ceiling names when the point breaks it.
    """
    cost = values.positive_int("cost_cents")
    margin = values.bp_frac("target_margin_bp")
    step = values.positive_int("price_step_cents")
    ceiling_price = values.integer("max_price_cents")
    if margin < 0 or margin >= 1:
        raise out_of_range("target_margin_bp must be inside 0..9999", field="target_margin_bp")
    if ceiling_price < 0:
        raise out_of_range("max_price_cents must not be negative", field="max_price_cents")
    exact = Decimal(cost) / (1 - margin)
    ladder = ceil(exact / step) * step
    realised = pct(Decimal(ladder - cost), Decimal(ladder))
    return verdict_payload(
        "above_price_ceiling" if ceiling_price and ladder > ceiling_price else "ladder_healthy",
        exact_price_cents=v.quantize(exact),
        ladder_price_cents=ladder,
        uplift_cents=v.quantize(Decimal(ladder) - exact),
        realised_margin_pct=realised,
        margin_cents=ladder - cost,
    )


@C("price_cents:i cost_cents:i discount_bp:bp base_units:i lift_bp:bp")
def promotional_lift_margin(values: Values) -> dict[str, object]:
    """Whether promotional lift pays for the discount that bought it.

    Discount applies to every promoted unit, including the ones that
    would have sold at full price. Required lift is the volume gain
    at which promoted margin equals base margin; stated lift below
    it is dilutive however good the sales line looks.
    """
    price = values.positive_int("price_cents")
    cost = values.positive_int("cost_cents")
    discount = values.bp_frac("discount_bp")
    base_units = values.positive_int("base_units")
    lift = values.bp_frac("lift_bp")
    if discount < 0 or discount >= 1 or lift < 0:
        raise out_of_range("discount_bp inside 0..9999 and lift_bp not negative")
    promo_price = Decimal(price) * (1 - discount)
    promo_margin_each = promo_price - cost
    base_margin = Decimal(base_units) * (price - cost)
    promo_units = Decimal(base_units) * (1 + lift)
    promo_margin = promo_units * promo_margin_each
    required_lift = (
        pct(base_margin / promo_margin_each - base_units, Decimal(base_units))
        if promo_margin_each > 0
        else None
    )
    return verdict_payload(
        "below_cost"
        if promo_margin_each <= 0
        else "promo_profitable"
        if promo_margin >= base_margin
        else "promo_dilutive",
        promo_price_cents=v.quantize(promo_price),
        promo_units=v.quantize(promo_units),
        base_margin_cents=int(base_margin),
        promo_margin_cents=v.quantize(promo_margin),
        incremental_margin_cents=v.quantize(promo_margin - base_margin),
        required_lift_pct=required_lift,
    )


@C("units:i price_cents:i cost_cents:i return_bp:bp return_handling_cents:i resale_bp:bp=5000")
def return_rate_margin(values: Values) -> dict[str, object]:
    """Margin after returns: handling cost and resale recovery.

    Returned units were cut, sewn, shipped and handled twice, and
    resell at a recovery share of price if at all. Net margin sets
    kept revenue plus recovery against full production cost, so a
    high return rate cannot hide behind gross sales.
    """
    units = values.positive_int("units")
    price = values.positive_int("price_cents")
    cost = values.positive_int("cost_cents")
    return_rate = values.bp_frac("return_bp")
    handling = values.integer("return_handling_cents")
    resale = values.bp_frac("resale_bp")
    if return_rate < 0 or return_rate > 1 or resale < 0 or resale > 1 or handling < 0:
        raise out_of_range("return_bp and resale_bp inside 0..10000, handling not negative")
    returned = Decimal(units) * return_rate
    kept = Decimal(units) - returned
    kept_revenue = kept * price
    recovery = returned * price * resale
    production_cost = Decimal(units * cost)
    handling_cost = returned * handling
    net = kept_revenue + recovery - production_cost - handling_cost
    gross = Decimal(units * price)
    return verdict_payload(
        "returns_erode" if net < 0 else "thin" if pct(net, gross) < 10 else "healthy",
        returned_units=v.quantize(returned),
        kept_units=v.quantize(kept),
        kept_revenue_cents=v.quantize(kept_revenue),
        resale_recovery_cents=v.quantize(recovery),
        handling_cost_cents=v.quantize(handling_cost),
        net_margin_cents=v.quantize(net),
        effective_margin_pct=pct(net, gross),
    )


@C("price_cents:i cost_cents:i wholesale_discount_bp:bp direct_fees_bp:bp fulfilment_cents:i")
def channel_margin_compare(values: Values) -> dict[str, object]:
    """Wholesale margin against direct margin on the same garment.

    Wholesale gives the retailer a discount and ships cartons;
    direct keeps the ticket price and pays platform fees plus
    per-order fulfilment. Break-even fulfilment is the per-unit
    spend at which the channels tie.
    """
    price = values.positive_int("price_cents")
    cost = values.positive_int("cost_cents")
    wholesale_discount = values.bp_frac("wholesale_discount_bp")
    direct_fees = values.bp_frac("direct_fees_bp")
    fulfilment = values.integer("fulfilment_cents")
    if wholesale_discount < 0 or wholesale_discount >= 1:
        raise out_of_range("wholesale_discount_bp must be inside 0..9999")
    if direct_fees < 0 or direct_fees >= 1 or fulfilment < 0:
        raise out_of_range("direct_fees_bp inside 0..9999, fulfilment not negative")
    wholesale_price = Decimal(price) * (1 - wholesale_discount)
    wholesale_margin = wholesale_price - cost
    direct_net = Decimal(price) * (1 - direct_fees) - fulfilment
    direct_margin = direct_net - cost
    break_even_fulfilment = Decimal(price) * (1 - direct_fees) - wholesale_price
    return verdict_payload(
        "direct_better" if direct_margin > wholesale_margin else "wholesale_better",
        wholesale_price_cents=v.quantize(wholesale_price),
        wholesale_margin_cents=v.quantize(wholesale_margin),
        direct_net_cents=v.quantize(direct_net),
        direct_margin_cents=v.quantize(direct_margin),
        margin_difference_cents=v.quantize(direct_margin - wholesale_margin),
        break_even_fulfilment_cents=v.quantize(break_even_fulfilment),
    )


@C("units:i price_cents:i royalty_bp:bp minimum_guarantee_cents:i advance_cents:i=0")
def licence_royalty_cost(values: Values) -> dict[str, object]:
    """Licence royalty earned against the minimum guarantee.

    A licence pays the greater of earned royalty and the guarantee;
    an advance is recovered against that payable, not added to it.
    When the guarantee binds, the shortfall is the cost of volume
    that did not arrive.
    """
    units = values.positive_int("units")
    price = values.positive_int("price_cents")
    royalty_rate = values.bp_frac("royalty_bp")
    guarantee = values.integer("minimum_guarantee_cents")
    advance = values.integer("advance_cents")
    if royalty_rate < 0 or royalty_rate > 1 or guarantee < 0 or advance < 0:
        raise out_of_range("royalty_bp inside 0..10000, guarantee and advance not negative")
    earned = Decimal(units * price) * royalty_rate
    payable = max(earned, Decimal(guarantee))
    return verdict_payload(
        "guarantee_binds" if earned < guarantee else "royalty_earns_out",
        earned_royalty_cents=v.quantize(earned),
        payable_cents=v.quantize(payable),
        guarantee_shortfall_cents=v.quantize(max(Decimal(guarantee) - earned, Decimal(0))),
        net_after_advance_cents=v.quantize(max(payable - advance, Decimal(0))),
        royalty_per_unit_cents=v.quantize(payable / units),
    )


CHANNEL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
