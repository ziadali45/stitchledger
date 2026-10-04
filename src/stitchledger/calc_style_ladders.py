"""Style ladders: target headroom, consumption and trim depth.

The ladder half of the style-depth family, split so each module
reads as one table; registry order is preserved in the production
binder.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, paired_lengths, pct
from stitchledger.engine import production as C
from stitchledger.errors import out_of_range


@C("estimated_costs_cents:t target_costs_cents:t")
def style_target_headroom(values: Values) -> CalcResult:
    """Estimated style costs against their target costs, style by style.

    Headroom summed across styles lets one cheap basic subsidise a
    tailored style already over target; overrun is summed only
    where estimate passes target, and the worst overrun share
    names the style pricing must revisit first.
    """
    estimated = values.int_list("estimated_costs_cents")
    targets = values.int_list("target_costs_cents")
    styles = paired_lengths(estimated, targets, "estimated_costs_cents/target_costs_cents")
    if any(target <= 0 for target in targets):
        raise out_of_range(
            "target_costs_cents entries must be positive", field="target_costs_cents"
        )
    overruns = [
        est - target for est, target in zip(estimated, targets, strict=True) if est > target
    ]
    worst_overrun = max(
        (
            pct(Decimal(est - target), Decimal(target))
            for est, target in zip(estimated, targets, strict=True)
            if est > target
        ),
        default=Decimal(0),
    )
    total_estimated = sum(estimated)
    total_target = sum(targets)
    headroom = total_target - total_estimated
    if overruns:
        verdict = "style_target_overrun"
    elif Decimal(headroom) * 10 < Decimal(total_target):
        verdict = "style_target_tight"
    else:
        verdict = "style_target_covered"
    return verdict, {
        "styles": styles,
        "total_estimated_cents": total_estimated,
        "total_target_cents": total_target,
        "headroom_cents": headroom,
        "styles_over_target": len(overruns),
        "total_overrun_cents": sum(overruns),
        "worst_overrun_pct": worst_overrun,
    }


@C("planned_consumption:t actual_consumption:t tolerance_bp:bp=500")
def consumption_variance_ladder(values: Values) -> CalcResult:
    """Actual consumption per BOM line against the planned figure.

    Variance summed across the pack lets an over-consuming fabric
    hide behind an under-consuming trim; lines past tolerance are
    counted individually, and the worst line variance names the
    consumption figure costing must re-measure.
    """
    planned = values.decimal_list("planned_consumption")
    actual = values.decimal_list("actual_consumption")
    lines = paired_lengths(planned, actual, "planned_consumption/actual_consumption")
    tolerance_bp = values.integer("tolerance_bp")
    if any(figure <= 0 for figure in planned):
        raise out_of_range(
            "planned_consumption entries must be positive", field="planned_consumption"
        )
    variances = [pct(act - plan, plan) for plan, act in zip(planned, actual, strict=True)]
    tolerance_pct = Decimal(tolerance_bp) / 100
    over_tolerance = sum(1 for variance in variances if variance > tolerance_pct)
    total_planned = sum(planned, Decimal(0))
    total_actual = sum(actual, Decimal(0))
    total_variance = pct(total_actual - total_planned, total_planned)
    if over_tolerance:
        verdict = "consumption_overrun"
    elif total_variance > 0:
        verdict = "consumption_watch"
    else:
        verdict = "consumption_within"
    return verdict, {
        "bom_lines": lines,
        "total_planned_consumption": v.quantize(total_planned, "0.0001"),
        "total_actual_consumption": v.quantize(total_actual, "0.0001"),
        "total_variance_pct": total_variance,
        "worst_line_variance_pct": max(variances),
        "lines_over_tolerance": over_tolerance,
        "lines_under_plan": sum(1 for variance in variances if variance < 0),
    }


@C("trim_lines_per_style:t max_trim_lines:i")
def trim_line_load(values: Values) -> CalcResult:
    """Trim BOM lines per style against a sourcing ceiling.

    Each trim line is a supplier, a minimum and a delivery to
    chase; styles past the ceiling carry sourcing risk out of
    proportion to their quantity, counted as a share of the range.
    """
    trim_lines = values.int_list("trim_lines_per_style")
    ceiling = values.positive_int("max_trim_lines")
    over = sum(1 for count in trim_lines if count > ceiling)
    over_share = pct(Decimal(over), Decimal(len(trim_lines)))
    if over_share >= 25:
        verdict = "trim_load_heavy"
    elif over:
        verdict = "trim_load_present"
    else:
        verdict = "trim_load_light"
    return verdict, {
        "styles": len(trim_lines),
        "total_trim_lines": sum(trim_lines),
        "mean_trim_lines": v.quantize(Decimal(sum(trim_lines)) / len(trim_lines)),
        "largest_trim_load": max(trim_lines),
        "styles_over_ceiling": over,
        "over_ceiling_share_pct": over_share,
    }


@C("skus_per_style:t barcoded_per_style:t")
def barcode_coverage_ladder(values: Values) -> CalcResult:
    """Barcoded SKUs per style against the SKUs the style sells.

    A style ships only as completely as its least-labelled size;
    coverage over all SKUs states the labelling gap, and fully
    covered styles state how much of the range could ship today.
    """
    skus = values.int_list("skus_per_style")
    barcoded = values.int_list("barcoded_per_style")
    styles = paired_lengths(skus, barcoded, "skus_per_style/barcoded_per_style")
    if any(done > total for total, done in zip(skus, barcoded, strict=True)):
        raise out_of_range(
            "barcoded_per_style cannot exceed skus_per_style", field="barcoded_per_style"
        )
    total_skus = sum(skus)
    total_barcoded = sum(barcoded)
    coverage = pct(Decimal(total_barcoded), Decimal(total_skus)) if total_skus else Decimal(0)
    if coverage >= 100:
        verdict = "barcode_complete"
    elif coverage >= 95:
        verdict = "barcode_nearly_complete"
    else:
        verdict = "barcode_gaps"
    return verdict, {
        "styles": styles,
        "total_skus": total_skus,
        "barcoded_skus": total_barcoded,
        "missing_barcodes": total_skus - total_barcoded,
        "barcode_coverage_pct": coverage,
        "fully_covered_styles": sum(
            1 for total, done in zip(skus, barcoded, strict=True) if done == total
        ),
        "styles_with_gaps": sum(
            1 for total, done in zip(skus, barcoded, strict=True) if done < total
        ),
    }


@C("units_per_sku:t min_sku_depth:i")
def sku_depth_profile(values: Values) -> CalcResult:
    """Units per SKU against the depth a SKU needs to be viable.

    Shallow SKUs still take a marker position, a barcode and a
    carton slot; their unit share prices the complexity tail
    against the units the range actually moves.
    """
    depths = values.int_list("units_per_sku")
    minimum = values.positive_int("min_sku_depth")
    if any(depth <= 0 for depth in depths):
        raise out_of_range("units_per_sku entries must be positive", field="units_per_sku")
    total_units = sum(depths)
    shallow = [depth for depth in depths if depth < minimum]
    shallow_share = pct(Decimal(sum(shallow)), Decimal(total_units))
    if shallow_share >= 10:
        verdict = "sku_depth_shallow_heavy"
    elif shallow:
        verdict = "sku_depth_shallow_present"
    else:
        verdict = "sku_depth_deep"
    return verdict, {
        "skus": len(depths),
        "total_units": total_units,
        "mean_sku_depth": v.quantize(Decimal(total_units) / len(depths)),
        "shallow_skus": len(shallow),
        "shallow_units": sum(shallow),
        "shallow_unit_share_pct": shallow_share,
        "deepest_sku_units": max(depths),
    }


@C("days_in_development:t stage_limit_days:i")
def style_development_ageing(values: Values) -> CalcResult:
    """Days styles have sat in development against a stage limit.

    Development days are sample-room and merchandiser capacity
    spent before an order; styles past the limit as a share of
    the pipeline state whether the range is moving or warehousing
    half-finished packs.
    """
    ageing = values.int_list("days_in_development")
    limit = values.positive_int("stage_limit_days")
    over_limit = sum(1 for days in ageing if days > limit)
    over_share = pct(Decimal(over_limit), Decimal(len(ageing)))
    if over_share >= 50:
        verdict = "development_stale"
    elif over_limit:
        verdict = "development_ageing"
    else:
        verdict = "development_fresh"
    return verdict, {
        "styles": len(ageing),
        "mean_development_days": v.quantize(Decimal(sum(ageing)) / len(ageing)),
        "oldest_style_days": max(ageing),
        "styles_over_limit": over_limit,
        "over_limit_share_pct": over_share,
        "total_style_days": sum(ageing),
    }


STYLE_LADDER_CALCS = calcs_from(__name__)
