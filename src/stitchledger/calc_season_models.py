"""Season planning arithmetic: range width, drops and markdown cadence.

A season is a portfolio of bets with expiry dates. These
calculators state drop cadence, markdown timing, carryover
share and size-curve depth so range plans carry arithmetic
beside the mood board.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("styles:i drops:i season_weeks:i")
def drop_cadence_plan(values: Values) -> CalcResult:
    """Styles per drop and weeks between drops for a season.

    Styles over drops and weeks over drops state launch
    cadence; against factory capacity it separates a range
    plan from a wish list with dates.
    """
    style_count = values.positive_int("styles")
    drop_count = values.positive_int("drops")
    season_weeks = values.positive_int("season_weeks")
    return "drops_crowded" if Decimal(season_weeks) / drop_count < 2 else "drops_spaced", {
        "styles_per_drop": v.quantize(Decimal(style_count) / drop_count),
        "weeks_between_drops": v.quantize(Decimal(season_weeks) / drop_count),
        "styles": style_count,
    }


@C("full_price_weeks:i season_weeks:i")
def markdown_timing_share(values: Values) -> CalcResult:
    """Full-price share of season before markdown begins.

    Full-price weeks over season weeks states selling window
    quality; below half, the range is planned to be marked
    down, whatever the margin sheet claims.
    """
    full_weeks = values.positive_int("full_price_weeks")
    season_weeks = values.positive_int("season_weeks")
    if full_weeks > season_weeks:
        raise out_of_range("full_price_weeks cannot exceed season_weeks", field="full_price_weeks")
    share = Decimal(full_weeks) / season_weeks
    return "markdown_early" if share < Decimal("0.5") else "markdown_held", {
        "full_price_share_pct": v.quantize(share * 100),
        "markdown_weeks": season_weeks - full_weeks,
        "season_weeks": season_weeks,
    }


@C("carryover_styles:i total_styles:i")
def carryover_range_share(values: Values) -> CalcResult:
    """Carryover share of a range against new-style risk.

    Carryover over total styles states proven versus new
    balance; extremes either way name the risk: stale range
    or unproven range.
    """
    carryover_count = values.positive_int("carryover_styles")
    total_count = values.positive_int("total_styles")
    if carryover_count > total_count:
        raise out_of_range("carryover_styles cannot exceed total_styles", field="carryover_styles")
    share = Decimal(carryover_count) / total_count
    verdict = (
        "carryover_heavy"
        if share > Decimal("0.6")
        else ("carryover_light" if share < Decimal("0.2") else "carryover_balanced")
    )
    return verdict, {
        "carryover_share_pct": v.quantize(share * 100),
        "new_styles": total_count - carryover_count,
        "total_styles": total_count,
    }


@C("units:i sizes:i stores:i")
def size_curve_depth(values: Values) -> CalcResult:
    """Units per size per store for a stated buy quantity.

    Units over sizes and stores states depth where customers
    meet it; below a handful, size availability is luck, not
    planning, whatever the total buy looks like.
    """
    unit_count = values.positive_int("units")
    size_count = values.positive_int("sizes")
    store_count = values.positive_int("stores")
    depth = Decimal(unit_count) / (size_count * store_count)
    return "depth_thin" if depth < 3 else "depth_held", {
        "units_per_size_store": v.quantize(depth),
        "units_per_store": v.quantize(Decimal(unit_count) / store_count),
        "units": unit_count,
    }


@C("budget:m styles:i average_cost:m")
def range_budget_fit(values: Values) -> CalcResult:
    """Range cost against season budget at average style cost.

    Styles times average cost against budget states fit;
    overrun beside it is the cut list size before sampling
    money is spent on styles that cannot ship.
    """
    budget_cents = values.positive_int("budget")
    style_count = values.positive_int("styles")
    average_cents = values.positive_int("average_cost")
    range_cents = style_count * average_cents
    return "range_over_budget" if range_cents > budget_cents else "range_fitted", {
        "range_cost_cents": range_cents,
        "budget_cents": budget_cents,
        "overrun_cents": max(range_cents - budget_cents, 0),
        "affordable_styles": budget_cents // average_cents,
    }


@C("sell_through_bp:bp weeks_elapsed:i season_weeks:i")
def sell_through_pace(values: Values) -> CalcResult:
    """Sell-through pace against elapsed season share.

    Sell-through over elapsed share states pace ratio; below
    one, markdown or replenishment decisions are already
    late, which the verdict names in season, not after it.
    """
    sell_share = values.bp_frac("sell_through_bp")
    elapsed_weeks = values.positive_int("weeks_elapsed")
    season_weeks = values.positive_int("season_weeks")
    if elapsed_weeks > season_weeks:
        raise out_of_range("weeks_elapsed cannot exceed season_weeks", field="weeks_elapsed")
    elapsed_share = Decimal(elapsed_weeks) / season_weeks
    pace = sell_share / elapsed_share if elapsed_share else Decimal(0)
    return "pace_behind" if pace < 1 else "pace_held", {
        "pace_ratio": v.quantize(pace, "0.0001"),
        "sell_through_pct": v.quantize(sell_share * 100),
        "elapsed_share_pct": v.quantize(elapsed_share * 100),
    }


@C("options:i colours:i sizes:i")
def sku_count_estimate(values: Values) -> CalcResult:
    """SKU count from options, colours and sizes in a range.

    Options times colours times sizes is the SKU explosion
    behind every range; stated plainly it prices complexity
    before sampling and stock commitments follow it.
    """
    option_count = values.positive_int("options")
    colour_count = values.positive_int("colours")
    size_count = values.positive_int("sizes")
    sku_total = option_count * colour_count * size_count
    return "skus_many" if sku_total > 5000 else "skus_held", {
        "skus": sku_total,
        "skus_per_option": colour_count * size_count,
        "options": option_count,
    }


@C("units_bought:i units_sold:i")
def terminal_stock_share(values: Values) -> CalcResult:
    """Terminal stock share left unsold at season end.

    Bought minus sold over bought states leftover exposure;
    units beside share price the clearance and storage the
    next season inherits.
    """
    bought_count = values.positive_int("units_bought")
    sold_count = values.integer("units_sold")
    if sold_count < 0 or sold_count > bought_count:
        raise out_of_range("units_sold must be between zero and units_bought", field="units_sold")
    leftover = bought_count - sold_count
    share = Decimal(leftover) / bought_count
    return "terminal_heavy" if share > Decimal("0.15") else "terminal_held", {
        "terminal_share_pct": v.quantize(share * 100),
        "leftover_units": leftover,
        "units_bought": bought_count,
    }


@C("price:m markdown_bp:bp units:i")
def markdown_value_loss(values: Values) -> CalcResult:
    """Markdown value loss on units at a stated markdown share.

    Price times markdown share times units is margin given
    back; per-unit loss beside total separates pricing
    mistakes from volume mistakes.
    """
    price_cents = values.positive_int("price")
    markdown_share = values.bp_frac("markdown_bp")
    unit_count = values.positive_int("units")
    per_unit = ceil(Decimal(price_cents) * markdown_share)
    return "markdown_deep" if markdown_share > Decimal("0.4") else "markdown_standard", {
        "loss_per_unit_cents": per_unit,
        "total_loss_cents": per_unit * unit_count,
        "markdown_pct": v.quantize(markdown_share * 100),
    }


@C("replenishment_weeks:i season_weeks:i")
def replenishment_window_share(values: Values) -> CalcResult:
    """Replenishment window share of season still available.

    Replenishment weeks over season weeks states chase
    opportunity; below a quarter, winners cannot be chased
    and the buy must be right first time.
    """
    replenishment_weeks = values.positive_int("replenishment_weeks")
    season_weeks = values.positive_int("season_weeks")
    if replenishment_weeks > season_weeks:
        raise out_of_range(
            "replenishment_weeks cannot exceed season_weeks", field="replenishment_weeks"
        )
    share = Decimal(replenishment_weeks) / season_weeks
    return "window_narrow" if share < Decimal("0.25") else "window_held", {
        "window_share_pct": v.quantize(share * 100),
        "replenishment_weeks": replenishment_weeks,
        "season_weeks": season_weeks,
    }


@C("samples:i styles:i sample_cost:m")
def sampling_cost_per_style(values: Values) -> CalcResult:
    """Sampling cost per style from sample volume and unit cost.

    Samples times unit cost over styles states development
    cost per adopted style; total beside it budgets the
    sample room as range investment, not overhead fog.
    """
    sample_count = values.positive_int("samples")
    style_count = values.positive_int("styles")
    unit_cents = values.positive_int("sample_cost")
    total_cents = sample_count * unit_cents
    return "sampling_dear" if total_cents // style_count > 50000 else "sampling_standard", {
        "total_sampling_cents": total_cents,
        "cents_per_style": ceil(Decimal(total_cents) / style_count),
        "samples_per_style": v.quantize(Decimal(sample_count) / style_count),
    }


@C("forecast_units:i actual_units:i")
def forecast_accuracy_share(values: Values) -> CalcResult:
    """Forecast accuracy from forecast against actual units.

    Error over actual states forecast quality symmetrically;
    signed error beside it shows bias direction, which is
    what planning can actually correct next season.
    """
    forecast_count = values.positive_int("forecast_units")
    actual_count = values.positive_int("actual_units")
    error = forecast_count - actual_count
    error_share = Decimal(abs(error)) / actual_count
    return "forecast_off" if error_share > Decimal("0.2") else "forecast_held", {
        "error_pct": v.quantize(error_share * 100),
        "signed_error_units": error,
        "accuracy_pct": v.quantize(max(Decimal(1) - error_share, Decimal(0)) * 100),
    }


SEASON_MODEL_CALCS: tuple[Calc, ...] = C.calcs
