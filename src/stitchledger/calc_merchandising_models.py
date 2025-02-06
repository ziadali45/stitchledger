"""Merchandising arithmetic: range planning, markdown and channel margin.

Garment costing prices one style; these models judge the range the
style sits in. Open-to-buy against a sales plan, sell-through
projection, markdown margin, assortment width against depth, ratio
packs, colourway fabric minimums, sample and development recovery,
tech-pack change cost, price-point ladders, promotional lift,
returns erosion, wholesale against direct channel margin, and
licence royalty against a minimum guarantee. Money is integer cents;
rates are basis points; fractional cents from a stated rate are
ceiled where the factory pays and stated where they are reported.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("finance")


def _ceil_decimal(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


@C(
    "beginning_inventory_cents:i ending_inventory_cents:i sales_plan_cents:i "
    "on_order_cents:i margin_bp:bp=5000"
)
def open_to_buy(values: Values) -> dict[str, object]:
    """Open-to-buy at cost from a sales plan and inventory targets.

    Planned purchases are the cost of planned sales plus the ending
    inventory target less what is already on hand; open-to-buy is
    what remains of that plan after orders already placed. A negative
    figure is overbought, not a rounding error, and is named so.
    """
    beginning = values.integer("beginning_inventory_cents")
    ending = values.integer("ending_inventory_cents")
    sales = values.positive_int("sales_plan_cents")
    on_order = values.integer("on_order_cents")
    margin = values.bp_frac("margin_bp")
    if beginning < 0 or ending < 0 or on_order < 0:
        raise out_of_range("inventory and on-order cents must not be negative")
    if margin < 0 or margin >= 1:
        raise out_of_range("margin_bp must be inside 0..9999", field="margin_bp")
    sales_cost = ceil(Decimal(sales) * (1 - margin))
    planned = sales_cost + ending - beginning
    open_cents = planned - on_order
    return verdict_payload(
        "overbought"
        if open_cents < 0
        else "tight"
        if planned > 0 and Decimal(open_cents) < Decimal(planned) / 10
        else "open",
        sales_cost_cents=sales_cost,
        planned_purchases_cents=planned,
        on_order_cents=on_order,
        open_to_buy_cents=open_cents,
        committed_pct=pct(Decimal(on_order), Decimal(planned)) if planned > 0 else Decimal(0),
    )


@C("received:i sold:i weeks_elapsed weeks_total:i")
def sell_through_forecast(values: Values) -> dict[str, object]:
    """Projected sell-through at the observed weekly selling rate.

    The projection caps at units received: a style cannot sell more
    than arrived. Weeks to clear at the observed rate prices how
    long the tail sits if nothing changes.
    """
    received = values.positive_int("received")
    sold = values.integer("sold")
    elapsed = values.positive("weeks_elapsed")
    total_weeks = values.positive_int("weeks_total")
    if sold < 0 or sold > received:
        raise out_of_range("sold must be inside 0..received", field="sold")
    if elapsed > total_weeks:
        raise out_of_range("weeks_elapsed must not exceed weeks_total", field="weeks_elapsed")
    weekly_rate = Decimal(sold) / elapsed
    remaining_weeks = Decimal(total_weeks) - elapsed
    projected = min(Decimal(received), Decimal(sold) + weekly_rate * remaining_weeks)
    projected_pct = pct(projected, Decimal(received))
    weeks_to_clear = Decimal(received - sold) / weekly_rate if weekly_rate > 0 else None
    return verdict_payload(
        "on_track" if projected_pct >= 85 else "slow" if projected_pct >= 60 else "markdown_risk",
        sell_through_pct=pct(Decimal(sold), Decimal(received)),
        weekly_rate_units=v.quantize(weekly_rate),
        projected_sold_units=v.quantize(projected),
        projected_sell_through_pct=projected_pct,
        weeks_to_clear=v.quantize(weeks_to_clear) if weeks_to_clear is not None else None,
        projected_leftover_units=v.quantize(Decimal(received) - projected),
    )


@C("cost_cents:i original_price_cents:i markdown_bp:bp units:i")
def markdown_margin(values: Values) -> dict[str, object]:
    """Margin left after a markdown, per unit and across the stock.

    The marked price rounds half-up to whole cents, as a ticket
    price must. Below cost is named before thin: clearing stock at a
    loss can be right, but it is never margin.
    """
    cost = values.positive_int("cost_cents")
    original = values.positive_int("original_price_cents")
    markdown = values.bp_frac("markdown_bp")
    units = values.positive_int("units")
    if markdown < 0 or markdown >= 1:
        raise out_of_range("markdown_bp must be inside 0..9999", field="markdown_bp")
    marked = int(
        (Decimal(original) * (1 - markdown)).quantize(Decimal("1"), rounding="ROUND_HALF_UP")
    )
    margin_each = marked - cost
    margin_pct = pct(Decimal(margin_each), Decimal(marked)) if marked else Decimal(0)
    return verdict_payload(
        "below_cost" if margin_each < 0 else "thin" if margin_pct < 10 else "healthy",
        marked_price_cents=marked,
        margin_per_unit_cents=margin_each,
        margin_pct=margin_pct,
        total_margin_cents=margin_each * units,
        stock_value_at_marked_cents=marked * units,
        markdown_value_cents=(original - marked) * units,
    )


@C(
    "styles:i colourways_per_style:i sizes_per_colourway:i units_per_sku:i "
    "unit_cost_cents:i min_units_per_sku:i=50"
)
def assortment_width_depth(values: Values) -> dict[str, object]:
    """Range width against depth: SKU count and inventory committed.

    Every style-colour-size combination is a SKU someone must cut,
    sew, pack and count. Depth below the stated minimum per SKU
    fragments the range: many SKUs, none with enough units to run
    efficiently.
    """
    styles = values.positive_int("styles")
    colourways = values.positive_int("colourways_per_style")
    sizes = values.positive_int("sizes_per_colourway")
    depth = values.positive_int("units_per_sku")
    unit_cost = values.positive_int("unit_cost_cents")
    minimum = values.positive_int("min_units_per_sku")
    skus = styles * colourways * sizes
    units = skus * depth
    return verdict_payload(
        "fragmented" if depth < minimum else "balanced",
        skus=skus,
        total_units=units,
        units_per_style=units // styles,
        inventory_cents=units * unit_cost,
        depth_vs_minimum_pct=pct(Decimal(depth), Decimal(minimum)),
    )


@C("ratio:t packs:i unit_cost_cents:i")
def ratio_pack_allocation(values: Values) -> dict[str, object]:
    """Units per size from a ratio pack, and the tail it creates.

    A ratio pack fixes the size curve before demand is known. The
    smallest size share names the tail: below a tenth of the pack,
    that size strands as leftover while core sizes stock out.
    """
    ratio = values.int_list("ratio")
    packs = values.positive_int("packs")
    unit_cost = values.positive_int("unit_cost_cents")
    if not ratio or any(entry <= 0 for entry in ratio):
        raise out_of_range("ratio entries must be positive", field="ratio")
    per_pack = sum(ratio)
    units_by_size = [entry * packs for entry in ratio]
    total = per_pack * packs
    smallest_share = pct(Decimal(min(ratio)), Decimal(per_pack))
    return verdict_payload(
        "tail_heavy" if smallest_share < 10 else "balanced",
        sizes=len(ratio),
        units_per_pack=per_pack,
        units_by_size=units_by_size,
        total_units=total,
        inventory_cents=total * unit_cost,
        smallest_size_share_pct=smallest_share,
        largest_size_share_pct=pct(Decimal(max(ratio)), Decimal(per_pack)),
    )


@C("fabric_minimum_m consumption_m order_quantity:i colourways:i wastage_bp:bp=300")
def colourway_minimum(values: Values) -> dict[str, object]:
    """Whether each colourway clears the fabric dye-lot minimum.

    Splitting an order across colourways splits the fabric buy with
    it. A colourway under the mill minimum either pays a surcharge,
    waits for a consolidated lot, or drops; the extra units that
    would clear the minimum price the decision.
    """
    minimum = values.positive("fabric_minimum_m")
    consumption = values.positive("consumption_m")
    quantity = values.positive_int("order_quantity")
    colourways = values.positive_int("colourways")
    wastage = values.bp_frac("wastage_bp")
    if wastage < 0:
        raise out_of_range("wastage_bp must not be negative", field="wastage_bp")
    units_each = quantity // colourways
    metres_each = Decimal(units_each) * consumption * (1 + wastage)
    units_needed = _ceil_decimal(minimum / (consumption * (1 + wastage)))
    return verdict_payload(
        "colourway_viable" if metres_each >= minimum else "below_fabric_minimum",
        units_per_colourway=units_each,
        fabric_per_colourway_m=v.quantize(metres_each, "0.001"),
        fabric_minimum_m=v.quantize(minimum, "0.001"),
        shortfall_m=v.quantize(max(minimum - metres_each, Decimal(0)), "0.001"),
        extra_units_per_colourway=max(units_needed - units_each, 0),
        remainder_units=quantity - units_each * colourways,
    )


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
        uplift_ceiled_cents=_ceil_decimal(uplift),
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
    break_even = _ceil_decimal(Decimal(development) / contribution)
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
    ladder = _ceil_decimal(exact / step) * step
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


MERCHANDISING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
