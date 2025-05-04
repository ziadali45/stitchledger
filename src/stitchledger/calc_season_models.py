"""Season planning arithmetic: range width, drops and markdown cadence.

A season is a portfolio of bets with expiry dates. These
calculators state drop cadence, markdown timing, carryover
share and size-curve depth so range plans carry arithmetic
beside the mood board.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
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


SEASON_MODEL_CALCS: tuple[Calc, ...] = C.calcs
