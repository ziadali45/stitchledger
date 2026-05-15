"""Style depth: tech-pack cost, bulletin balance and grade ladders.

A style header hides where its pack breaks: the one BOM line that
carries material cost, the bulletin that no longer sums to the
header SMV, the grade step that jumps. Each model states its list
inputs and answers in exact Decimal cents, minutes or centimetres,
with the verdict threshold declared in the body.
"""

from __future__ import annotations

from decimal import Decimal
from itertools import pairwise

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, paired_lengths, pct
from stitchledger.engine import production as C
from stitchledger.errors import out_of_range


def _style_median(entries: list[Decimal]) -> Decimal:
    """Exact median of a decimal list, halves kept as Decimal."""
    ordered = sorted(entries)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


@C("line_costs_cents:t target_cost_cents:i")
def bom_line_cost_ladder(values: Values) -> CalcResult:
    """BOM line costs summed against the style target cost.

    Material alone approaching target leaves nothing for labour and
    overhead; the largest line share also names the single fabric
    or trim whose price movement breaks the costing first.
    """
    line_costs = values.int_list("line_costs_cents")
    target = values.positive_int("target_cost_cents")
    material_total = sum(line_costs)
    material_share = pct(Decimal(material_total), Decimal(target))
    if material_share >= 75:
        verdict = "bom_cost_tight"
    elif material_share >= 50:
        verdict = "bom_cost_material"
    else:
        verdict = "bom_cost_light"
    return verdict, { "bom_lines": len(line_costs),
        "material_cost_cents": material_total,
        "target_cost_cents": target,
        "headroom_cents": target - material_total,
        "material_share_of_target_pct": material_share,
        "largest_line_cost_cents": max(line_costs),
        "largest_line_share_pct": pct(Decimal(max(line_costs)), Decimal(material_total))
        if material_total else Decimal(0),
        "mean_line_cost_cents": v.quantize(Decimal(material_total) / len(line_costs), "1"),
    }


@C("consumptions:t wastage_bp:t")
def bom_wastage_load(values: Values) -> CalcResult:
    """Per-garment consumptions grossed up by their wastage rates.

    Wastage judged line by line hides the weighted load: a high
    rate on the main fabric costs more than a higher rate on a
    label, so the weighted rate divides total wastage quantity by
    total net consumption across the pack.
    """
    consumptions = values.decimal_list("consumptions")
    wastage_rates = values.int_list("wastage_bp")
    lines = paired_lengths(consumptions, wastage_rates, "consumptions/wastage_bp")
    if any(consumption <= 0 for consumption in consumptions):
        raise out_of_range("consumptions entries must be positive", field="consumptions")
    net = sum(consumptions, Decimal(0))
    gross = sum((consumption * (1 + Decimal(rate) / 10_000)
                 for consumption, rate in zip(consumptions, wastage_rates, strict=True)),
                Decimal(0))
    wastage_quantity = gross - net
    weighted_bp = v.quantize(wastage_quantity / net * 10_000, "1")
    if weighted_bp >= 500:
        verdict = "bom_wastage_high"
    elif weighted_bp >= 250:
        verdict = "bom_wastage_material"
    else:
        verdict = "bom_wastage_light"
    return verdict, { "bom_lines": lines,
        "net_consumption": v.quantize(net, "0.0001"),
        "gross_consumption": v.quantize(gross, "0.0001"),
        "wastage_quantity": v.quantize(wastage_quantity, "0.0001"),
        "weighted_wastage_bp": weighted_bp,
        "highest_wastage_bp": max(wastage_rates),
    }


@C("operation_smv:t header_smv")
def operation_bulletin_balance(values: Values) -> CalcResult:
    """Operation bulletin SMV summed against the style header SMV.

    Capacity is planned from the header while lines are balanced
    from the bulletin; when the two drift apart every downstream
    plan inherits the gap, and the longest operation share names
    the bottleneck the bulletin already contains.
    """
    operations = values.decimal_list("operation_smv")
    header = values.positive("header_smv")
    if any(smv <= 0 for smv in operations):
        raise out_of_range("operation_smv entries must be positive", field="operation_smv")
    bulletin = sum(operations, Decimal(0))
    difference = bulletin - header
    difference_pct = pct(difference, header)
    if abs(difference_pct) <= 1:
        verdict = "bulletin_balanced"
    elif difference > 0:
        verdict = "bulletin_over_header"
    else:
        verdict = "bulletin_under_header"
    return verdict, { "operations": len(operations),
        "bulletin_smv": v.quantize(bulletin, "0.0001"),
        "header_smv": v.quantize(header, "0.0001"),
        "smv_difference": v.quantize(difference, "0.0001"),
        "smv_difference_pct": difference_pct,
        "longest_operation_smv": v.quantize(max(operations), "0.0001"),
        "longest_operation_share_pct": pct(max(operations), bulletin),
        "mean_operation_smv": v.quantize(bulletin / len(operations), "0.0001"),
    }


@C("grade_steps:t tolerance")
def grade_step_consistency(values: Values) -> CalcResult:
    """Grade steps across sizes against a deviation tolerance.

    A pattern graded by uneven steps fits the base size and drifts
    at the extremes; deviation from the mean step, not the step
    size itself, is what a fit session at the largest size feels.
    """
    steps = values.decimal_list("grade_steps")
    tolerance = values.positive("tolerance")
    if any(step <= 0 for step in steps):
        raise out_of_range("grade_steps entries must be positive", field="grade_steps")
    mean_step = sum(steps, Decimal(0)) / len(steps)
    deviations = [abs(step - mean_step) for step in steps]
    outside = sum(1 for deviation in deviations if deviation > tolerance)
    if outside:
        verdict = "grade_step_uneven"
    elif max(deviations) > tolerance / 2:
        verdict = "grade_step_watch"
    else:
        verdict = "grade_step_even"
    return verdict, { "steps": len(steps),
        "mean_grade_step": v.quantize(mean_step, "0.0001"),
        "smallest_step": v.quantize(min(steps), "0.0001"),
        "largest_step": v.quantize(max(steps), "0.0001"),
        "step_range": v.quantize(max(steps) - min(steps), "0.0001"),
        "largest_deviation": v.quantize(max(deviations), "0.0001"),
        "steps_outside_tolerance": outside,
    }


@C("measurements:t expected_step")
def size_measurement_ladder(values: Values) -> CalcResult:
    """Size measurements in ladder order against the expected step.

    Measurements must climb size by size; a flat or falling rung
    means two sizes fit the same body, and the largest step
    deviation from expectation names where the ladder jumps.
    """
    measurements = values.decimal_list("measurements")
    expected = values.positive("expected_step")
    if len(measurements) < 2:
        raise out_of_range("measurements must name at least two sizes", field="measurements")
    increments = [later - earlier for earlier, later in pairwise(measurements)]
    broken = sum(1 for increment in increments if increment <= 0)
    largest_deviation = max(abs(increment - expected) for increment in increments)
    if broken:
        verdict = "measurement_ladder_broken"
    elif largest_deviation > expected / 4:
        verdict = "measurement_ladder_irregular"
    else:
        verdict = "measurement_ladder_regular"
    return verdict, { "sizes": len(measurements),
        "smallest_measurement": v.quantize(min(measurements), "0.0001"),
        "largest_measurement": v.quantize(max(measurements), "0.0001"),
        "mean_increment": v.quantize(sum(increments, Decimal(0)) / len(increments), "0.0001"),
        "smallest_increment": v.quantize(min(increments), "0.0001"),
        "largest_increment": v.quantize(max(increments), "0.0001"),
        "non_climbing_rungs": broken,
        "largest_step_deviation": v.quantize(largest_deviation, "0.0001"),
    }


@C("rounds_per_style:t sample_cost_cents:i heavy_rounds:i=3")
def sample_round_burden(values: Values) -> CalcResult:
    """Sample rounds per style priced into a development burden.

    Every extra round is fabric, courier and merchandiser time
    before an order exists; the share of styles past the heavy
    round count states whether sampling is a gate or a loop, and
    first-pass styles state how often the pack was right first.
    """
    rounds = values.int_list("rounds_per_style")
    sample_cost = values.positive_int("sample_cost_cents")
    heavy_rounds = values.positive_int("heavy_rounds")
    if any(count <= 0 for count in rounds):
        raise out_of_range("rounds_per_style entries must be positive",
                            field="rounds_per_style")
    total_rounds = sum(rounds)
    heavy_styles = sum(1 for count in rounds if count > heavy_rounds)
    heavy_share = pct(Decimal(heavy_styles), Decimal(len(rounds)))
    mean_rounds = Decimal(total_rounds) / len(rounds)
    if heavy_share >= 25:
        verdict = "sample_burden_heavy"
    elif mean_rounds > 2:
        verdict = "sample_burden_material"
    else:
        verdict = "sample_burden_light"
    return verdict, { "styles": len(rounds),
        "total_sample_rounds": total_rounds,
        "mean_rounds_per_style": v.quantize(mean_rounds),
        "heavy_round_styles": heavy_styles,
        "heavy_round_share_pct": heavy_share,
        "first_pass_styles": sum(1 for count in rounds if count == 1),
        "sample_cost_total_cents": total_rounds * sample_cost,
    }


@C("open_comments:t critical_comments:t")
def fit_comment_closure_load(values: Values) -> CalcResult:
    """Open fit comments per style with their critical subset.

    Open comments block approval in proportion to severity, not
    count: the critical share of the open load states whether the
    fit queue is wording or pattern, and styles carrying critical
    comments name how wide the blockage spreads.
    """
    open_comments = values.int_list("open_comments")
    critical = values.int_list("critical_comments")
    styles = paired_lengths(open_comments, critical, "open_comments/critical_comments")
    if any(crit > opened for opened, crit in zip(open_comments, critical, strict=True)):
        raise out_of_range("critical_comments cannot exceed open_comments",
                            field="critical_comments")
    total_open = sum(open_comments)
    total_critical = sum(critical)
    critical_share = pct(Decimal(total_critical), Decimal(total_open)) if total_open else Decimal(0)
    if critical_share >= 25:
        verdict = "fit_critical_heavy"
    elif total_critical:
        verdict = "fit_critical_present"
    else:
        verdict = "fit_comments_clear"
    return verdict, { "styles": styles,
        "total_open_comments": total_open,
        "total_critical_comments": total_critical,
        "critical_share_pct": critical_share,
        "styles_with_critical": sum(1 for crit in critical if crit > 0),
        "mean_open_per_style": v.quantize(Decimal(total_open) / styles),
        "largest_open_load": max(open_comments),
    }


@C("section_weights:t present_flags:t")
def techpack_completeness_score(values: Values) -> CalcResult:
    """Weighted tech-pack sections present against the whole pack.

    Sections are not equal: a missing measurement chart blocks
    grading while a missing care label blocks only packing, so
    completeness weights each section and the missing weight
    states how much of the pack is still unwritten.
    """
    weights = values.int_list("section_weights")
    flags = values.int_list("present_flags")
    sections = paired_lengths(weights, flags, "section_weights/present_flags")
    if any(weight <= 0 for weight in weights):
        raise out_of_range("section_weights entries must be positive", field="section_weights")
    if any(flag not in (0, 1) for flag in flags):
        raise out_of_range("present_flags entries must be 0 or 1", field="present_flags")
    total_weight = sum(weights)
    present_weight = sum(weight for weight, flag in zip(weights, flags, strict=True) if flag)
    score = pct(Decimal(present_weight), Decimal(total_weight))
    if score >= 100:
        verdict = "techpack_complete"
    elif score >= 80:
        verdict = "techpack_nearly_complete"
    else:
        verdict = "techpack_incomplete"
    return verdict, { "sections": sections,
        "total_section_weight": total_weight,
        "present_section_weight": present_weight,
        "missing_section_weight": total_weight - present_weight,
        "missing_sections": sum(1 for flag in flags if flag == 0),
        "completeness_score_pct": score,
    }


@C("style_smv:t")
def style_smv_spread(values: Values) -> CalcResult:
    """Style SMV values spread around their median.

    A range whose SMV runs from basics to tailored pieces cannot
    share one line plan; styles past twice the median are the
    styles that need their own balancing, counted against the
    median rather than a mean the extremes drag.
    """
    smv_values = values.decimal_list("style_smv")
    if any(smv <= 0 for smv in smv_values):
        raise out_of_range("style_smv entries must be positive", field="style_smv")
    median_smv = _style_median(smv_values)
    heavy_styles = sum(1 for smv in smv_values if smv > median_smv * 2)
    heavy_share = pct(Decimal(heavy_styles), Decimal(len(smv_values)))
    if heavy_share >= 25:
        verdict = "style_smv_spread_wide"
    elif heavy_styles:
        verdict = "style_smv_spread_mixed"
    else:
        verdict = "style_smv_spread_even"
    return verdict, { "styles": len(smv_values),
        "mean_smv": v.quantize(sum(smv_values, Decimal(0)) / len(smv_values), "0.0001"),
        "median_smv": v.quantize(median_smv, "0.0001"),
        "smallest_smv": v.quantize(min(smv_values), "0.0001"),
        "largest_smv": v.quantize(max(smv_values), "0.0001"),
        "styles_over_double_median": heavy_styles,
        "heavy_style_share_pct": heavy_share,
    }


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
        raise out_of_range("target_costs_cents entries must be positive",
                            field="target_costs_cents")
    overruns = [est - target for est, target in zip(estimated, targets, strict=True)
                if est > target]
    worst_overrun = max((pct(Decimal(est - target), Decimal(target))
                         for est, target in zip(estimated, targets, strict=True)
                         if est > target), default=Decimal(0))
    total_estimated = sum(estimated)
    total_target = sum(targets)
    headroom = total_target - total_estimated
    if overruns:
        verdict = "style_target_overrun"
    elif Decimal(headroom) * 10 < Decimal(total_target):
        verdict = "style_target_tight"
    else:
        verdict = "style_target_covered"
    return verdict, { "styles": styles,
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
        raise out_of_range("planned_consumption entries must be positive",
                            field="planned_consumption")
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
    return verdict, { "bom_lines": lines,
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
    return verdict, { "styles": len(trim_lines),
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
        raise out_of_range("barcoded_per_style cannot exceed skus_per_style",
                            field="barcoded_per_style")
    total_skus = sum(skus)
    total_barcoded = sum(barcoded)
    coverage = pct(Decimal(total_barcoded), Decimal(total_skus)) if total_skus else Decimal(0)
    if coverage >= 100:
        verdict = "barcode_complete"
    elif coverage >= 95:
        verdict = "barcode_nearly_complete"
    else:
        verdict = "barcode_gaps"
    return verdict, { "styles": styles,
        "total_skus": total_skus,
        "barcoded_skus": total_barcoded,
        "missing_barcodes": total_skus - total_barcoded,
        "barcode_coverage_pct": coverage,
        "fully_covered_styles": sum(1 for total, done in zip(skus, barcoded, strict=True)
                                     if done == total),
        "styles_with_gaps": sum(1 for total, done in zip(skus, barcoded, strict=True)
                                 if done < total),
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
    return verdict, { "skus": len(depths),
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
    return verdict, { "styles": len(ageing),
        "mean_development_days": v.quantize(Decimal(sum(ageing)) / len(ageing)),
        "oldest_style_days": max(ageing),
        "styles_over_limit": over_limit,
        "over_limit_share_pct": over_share,
        "total_style_days": sum(ageing),
    }


STYLE_DEPTH_CALCS = calcs_from(__name__)
