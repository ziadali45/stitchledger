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


C.models(
    "drop-cadence-plan|styles:i drops:i season_weeks:i|style_count:positive_int:styles,"
    "drop_count:positive_int:drops,season_weeks:positive_int:season_weeks|-|drops_crowded "
    "drops_spaced Decimal(season_weeks) / drop_count < 2|"
    "styles_per_drop=v.quantize(Decimal(style_count) / drop_count);"
    "weeks_between_drops=v.quantize(Decimal(season_weeks) / drop_count);styles=style_count|"
    "Styles per drop and weeks between drops for a season.~Styles over drops and weeks over "
    "drops state launch cadence, against factory capacity it separates a range plan from a "
    "wish list with dates.",
    "size-curve-depth|units:i sizes:i stores:i|unit_count:positive_int:units,"
    "size_count:positive_int:sizes,store_count:positive_int:stores|depth=Decimal(unit_count) / "
    "(size_count * store_count)|depth_thin depth_held depth < 3|"
    "units_per_size_store=v.quantize(depth);units_per_store=v.quantize(Decimal(unit_count) / "
    "store_count);units=unit_count|Units per size per store for a stated buy quantity.~Units "
    "over sizes and stores states depth where customers meet it, below a handful, size "
    "availability is luck, not planning, whatever the total buy looks like.",
    "sku-count-estimate|options:i colours:i sizes:i|option_count:positive_int:options,"
    "colour_count:positive_int:colours,size_count:positive_int:sizes|sku_total=option_count * "
    "colour_count * size_count|skus_many skus_held sku_total > 5000|skus=sku_total;"
    "skus_per_option=colour_count * size_count;options=option_count|SKU count from options, "
    "colours and sizes in a range.~Options times colours times sizes is the SKU explosion "
    "behind every range, stated plainly it prices complexity before sampling and stock "
    "commitments follow it.",
    "markdown-value-loss|price:m markdown_bp:bp units:i|price_cents:positive_int:price,"
    "markdown_share:bp_frac:markdown_bp,unit_count:positive_int:units|"
    "per_unit=ceil(Decimal(price_cents) * markdown_share)|markdown_deep markdown_standard "
    "markdown_share > Decimal('0.4')|loss_per_unit_cents=per_unit;total_loss_cents=per_unit * "
    "unit_count;markdown_pct=v.quantize(markdown_share * 100)|Markdown value loss on units at "
    "a stated markdown share.~Price times markdown share times units is margin given back, "
    "per-unit loss beside total separates pricing mistakes from volume mistakes.",
    "forecast-accuracy-share|forecast_units:i actual_units:i|"
    "forecast_count:positive_int:forecast_units,actual_count:positive_int:actual_units|"
    "error=forecast_count - actual_count;error_share=Decimal(abs(error)) / actual_count|"
    "forecast_off forecast_held error_share > Decimal('0.2')|error_pct=v.quantize(error_share "
    "* 100);signed_error_units=error;accuracy_pct=v.quantize(max(Decimal(1) - error_share, "
    "Decimal(0)) * 100)|Forecast accuracy from forecast against actual units.~Error over "
    "actual states forecast quality symmetrically, signed error beside it shows bias direction,"
    " which is what planning can actually correct next season.",
)


C.models(
    "markdown-timing-share|full_price_weeks:i season_weeks:i|"
    "full_weeks:positive_int:full_price_weeks,season_weeks:positive_int:season_weeks|"
    "!2:out_of_range:full_price_weeks cannot exceed season_weeks:full_price_weeks:full_weeks > "
    "season_weeks;share=Decimal(full_weeks) / season_weeks|markdown_early markdown_held share "
    "< Decimal('0.5')|full_price_share_pct=v.quantize(share * 100);markdown_weeks=season_weeks "
    "- full_weeks;season_weeks=season_weeks|Full-price share of season before markdown "
    "begins.~Full-price weeks over season weeks states selling window quality, below half, the "
    "range is planned to be marked down, whatever the margin sheet claims.",
    "sell-through-pace|sell_through_bp:bp weeks_elapsed:i season_weeks:i|"
    "sell_share:bp_frac:sell_through_bp,elapsed_weeks:positive_int:weeks_elapsed,"
    "season_weeks:positive_int:season_weeks|!2:out_of_range:weeks_elapsed cannot exceed "
    "season_weeks:weeks_elapsed:elapsed_weeks > season_weeks;"
    "elapsed_share=Decimal(elapsed_weeks) / season_weeks;pace=sell_share / elapsed_share if "
    "elapsed_share else Decimal(0)|pace_behind pace_held pace < 1|pace_ratio=v.quantize(pace, "
    "'0.0001');sell_through_pct=v.quantize(sell_share * 100);"
    "elapsed_share_pct=v.quantize(elapsed_share * 100)|Sell-through pace against elapsed "
    "season share.~Sell-through over elapsed share states pace ratio, below one, markdown or "
    "replenishment decisions are already late, which the verdict names in season, not after it.",
    "terminal-stock-share|units_bought:i units_sold:i|bought_count:positive_int:units_bought,"
    "sold_count:integer:units_sold|!2:out_of_range:units_sold must be between zero and "
    "units_bought:units_sold:sold_count < 0 or sold_count > bought_count;leftover=bought_count "
    "- sold_count;share=Decimal(leftover) / bought_count|terminal_heavy terminal_held share > "
    "Decimal('0.15')|terminal_share_pct=v.quantize(share * 100);leftover_units=leftover;"
    "units_bought=bought_count|Terminal stock share left unsold at season end.~Bought minus "
    "sold over bought states leftover exposure, units beside share price the clearance and "
    "storage the next season inherits.",
    "replenishment-window-share|replenishment_weeks:i season_weeks:i|"
    "replenishment_weeks:positive_int:replenishment_weeks,"
    "season_weeks:positive_int:season_weeks|!2:out_of_range:replenishment_weeks cannot exceed "
    "season_weeks:replenishment_weeks:replenishment_weeks > season_weeks;"
    "share=Decimal(replenishment_weeks) / season_weeks|window_narrow window_held share < "
    "Decimal('0.25')|window_share_pct=v.quantize(share * 100);"
    "replenishment_weeks=replenishment_weeks;season_weeks=season_weeks|Replenishment window "
    "share of season still available.~Replenishment weeks over season weeks states chase "
    "opportunity, below a quarter, winners cannot be chased and the buy must be right first "
    "time.",
)

SEASON_MODEL_CALCS: tuple[Calc, ...] = C.calcs
