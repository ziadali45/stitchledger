"""Range planning arithmetic: open-to-buy, sell-through, markdown, assortment, ratio packs
and colourway minimums. Money is integer cents; rates are basis points."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("finance")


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
    units_needed = ceil(minimum / (consumption * (1 + wastage)))
    return verdict_payload(
        "colourway_viable" if metres_each >= minimum else "below_fabric_minimum",
        units_per_colourway=units_each,
        fabric_per_colourway_m=v.quantize(metres_each, "0.001"),
        fabric_minimum_m=v.quantize(minimum, "0.001"),
        shortfall_m=v.quantize(max(minimum - metres_each, Decimal(0)), "0.001"),
        extra_units_per_colourway=max(units_needed - units_each, 0),
        remainder_units=quantity - units_each * colourways,
    )


RANGE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
