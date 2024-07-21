"""Statistical quality arithmetic: control limits, agreement and severity."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("quality")


def p_chart_limits(values: Values) -> dict[str, object]:
    """Three-sigma control limits for a defect proportion p-chart.

    The centre line is the pooled defect rate; limits widen for small
    subgroups, which is why a single bad hour in a small sample is not
    automatically a special cause. The lower limit floors at zero.
    """
    inspected = i(values, "total_inspected")
    defects = i(values, "total_defects")
    subgroup = i(values, "subgroup_size")
    if inspected <= 0 or subgroup <= 0:
        raise unusable("out_of_range", "inspected and subgroup_size must be positive")
    if defects > inspected:
        raise unusable(
            "out_of_range", "total_defects cannot exceed total_inspected", field="total_defects"
        )
    p_bar = defects / inspected
    spread = 3 * math.sqrt(p_bar * (1 - p_bar) / subgroup)
    return {
        "centre_line_pct": v.quantize(Decimal(str(p_bar * 100)), "0.0001"),
        "upper_limit_pct": v.quantize(Decimal(str(min(p_bar + spread, 1) * 100)), "0.0001"),
        "lower_limit_pct": v.quantize(Decimal(str(max(p_bar - spread, 0) * 100)), "0.0001"),
        "subgroup_size": subgroup,
    }


def kappa_agreement(values: Values) -> dict[str, object]:
    """Cohen's kappa for two inspectors grading the same pieces.

    Raw agreement flatters when most pieces pass; kappa discounts the
    agreement expected by chance from each inspector's pass rate, so
    0.60 is the usual floor for trusting inline grading calls.
    """
    observed = Decimal(i(values, "observed_agreement_bp")) / 10000
    expected = Decimal(i(values, "expected_agreement_bp")) / 10000
    if expected >= 1:
        raise unusable(
            "out_of_range",
            "expected_agreement_bp must be below 10000",
            field="expected_agreement_bp",
        )
    kappa = (observed - expected) / (1 - expected)
    if kappa >= Decimal("0.80"):
        verdict = "almost_perfect"
    elif kappa >= Decimal("0.60"):
        verdict = "substantial"
    elif kappa >= Decimal("0.40"):
        verdict = "moderate"
    elif kappa >= 0:
        verdict = "fair_or_slight"
    else:
        verdict = "worse_than_chance"
    return {
        "kappa": v.quantize(kappa, "0.0001"),
        "observed_agreement_pct": pct(observed, Decimal(1)),
        "expected_agreement_pct": pct(expected, Decimal(1)),
        "verdict": verdict,
    }


def tolerance_stack(values: Values) -> dict[str, object]:
    """Worst-case and root-sum-square stack of equal tolerances.

    Pattern pieces that each vary by the stated tolerance stack
    linearly in the worst case but only with the square root of the
    component count statistically; clearance must cover the basis
    the buyer actually inspects against.
    """
    each = positive(values, "tolerance_each_mm")
    components = positive_int(values, "components")
    clearance = d(values, "clearance_mm")
    worst = each * components
    rss = each * Decimal(str(math.sqrt(components)))
    return {
        "worst_case_mm": v.quantize(worst, "0.0001"),
        "rss_mm": v.quantize(rss, "0.0001"),
        "clearance_mm": v.quantize(clearance, "0.0001"),
        "worst_case_margin_mm": v.quantize(clearance - worst, "0.0001"),
        "rss_margin_mm": v.quantize(clearance - rss, "0.0001"),
        "verdict": "fits_worst_case"
        if clearance >= worst
        else "fits_statistically"
        if clearance >= rss
        else "interference",
    }


def aql_switching(values: Values) -> dict[str, object]:
    """Next inspection severity from consecutive lot outcomes.

    Declared switching rule: five consecutive accepts move normal to
    reduced; two rejects in the last five lots move normal to
    tightened; five consecutive accepts under tightened return to
    normal. Anything else holds the current severity.
    """
    severity = str(values.get("severity", "normal"))
    if severity not in {"normal", "tightened", "reduced"}:
        raise unusable(
            "bad_choice", "severity must be normal, tightened or reduced", field="severity"
        )
    accepts = i(values, "consecutive_accepts")
    rejects = i(values, "rejects_in_last_five")
    if accepts < 0 or not 0 <= rejects <= 5:
        raise unusable("out_of_range", "accepts cannot be negative; rejects are within five lots")
    if severity == "normal" and rejects >= 2:
        nxt, reason = "tightened", "two rejects in five lots"
    elif severity == "normal" and accepts >= 5:
        nxt, reason = "reduced", "five consecutive accepts"
    elif severity == "tightened" and accepts >= 5:
        nxt, reason = "normal", "five consecutive accepts under tightened"
    elif severity == "reduced" and rejects >= 1:
        nxt, reason = "normal", "reject under reduced inspection"
    else:
        nxt, reason = severity, "no switching rule triggered"
    return {"current_severity": severity, "next_severity": nxt, "reason": reason}


def defect_severity_score(values: Values) -> dict[str, object]:
    """Weighted defect score per hundred inspected pieces.

    Critical defects weigh ten, major three, minor one, so a single
    critical defect cannot hide inside a low raw defect count.
    """
    inspected = Decimal(positive_int(values, "inspected"))
    critical = i(values, "critical")
    major = i(values, "major")
    minor = i(values, "minor")
    if min(critical, major, minor) < 0:
        raise unusable("out_of_range", "defect counts cannot be negative")
    weighted = Decimal(critical * 10 + major * 3 + minor)
    score = weighted / inspected * 100
    verdict = (
        "critical_present"
        if critical
        else "major_only"
        if major
        else "minor_only"
        if minor
        else "clean"
    )
    return {
        "weighted_defects": int(weighted),
        "score_per_hundred": v.quantize(score),
        "defects_per_hundred": v.quantize(Decimal(critical + major + minor) / inspected * 100),
        "verdict": verdict,
    }


def sample_lead_time(values: Values) -> dict[str, object]:
    """Approval lead time across expected sample rounds.

    Each round costs making days plus courier plus buyer review; the
    expected rounds (from the historical first-pass approval rate)
    decide whether sampling fits before the fabric booking deadline.
    """
    making = positive_int(values, "making_days")
    courier = i(values, "courier_days")
    review = positive_int(values, "review_days")
    first_pass_bp = i(values, "first_pass_bp")
    available = i(values, "available_days")
    if courier < 0 or available < 0 or not 0 < first_pass_bp <= 10_000:
        raise unusable("out_of_range", "days cannot be negative; first_pass_bp within 1..10000")
    per_round = making + courier + review
    expected_rounds = Decimal(10_000) / Decimal(first_pass_bp)
    expected_days = Decimal(per_round) * expected_rounds
    return {
        "days_per_round": per_round,
        "expected_rounds": v.quantize(expected_rounds, "0.01"),
        "expected_days": ceil(expected_days),
        "slack_days": available - ceil(expected_days),
        "verdict": "fits" if ceil(expected_days) <= available else "overruns",
    }


def approval_buffer(values: Values) -> dict[str, object]:
    """Buffer between PP approval and the cutting start date.

    Cutting cannot wait for approval, so the buffer is stated in days
    and as a share of the remaining production window; a negative
    buffer means the order is already planned to cut unapproved.
    """
    days_to_cutting = i(values, "days_to_cutting")
    approval_days = positive_int(values, "expected_approval_days")
    production_window = positive_int(values, "production_window_days")
    buffer_days = days_to_cutting - approval_days
    return {
        "buffer_days": buffer_days,
        "buffer_pct_of_window": pct(Decimal(buffer_days), Decimal(production_window)),
        "verdict": "safe"
        if buffer_days >= 3
        else ("tight" if buffer_days >= 0 else "cutting_at_risk"),
    }


def fit_iteration_cost(values: Values) -> dict[str, object]:
    """Cost of one fit iteration: sample making, courier and pattern work.

    Charged against the style development budget so a fourth fit round
    is a priced decision, not a free resubmission.
    """
    pieces = positive_int(values, "sample_pieces")
    making_cents = Decimal(positive_int(values, "making_cents_per_piece"))
    courier_cents = Decimal(i(values, "courier_cents"))
    pattern_hours = d(values, "pattern_hours")
    pattern_rate = Decimal(positive_int(values, "pattern_rate_cents_per_hour"))
    if courier_cents < 0 or pattern_hours < 0:
        raise unusable("out_of_range", "courier and pattern hours cannot be negative")
    making = making_cents * pieces
    pattern = pattern_hours * pattern_rate
    total = making + courier_cents + pattern
    return {
        "making_cents": ceil(making),
        "courier_cents": ceil(courier_cents),
        "pattern_cents": ceil(pattern),
        "total_cents": ceil(total),
        "total_usd": v.format_money(ceil(total)),
        "verdict": "priced",
    }


def size_set_coverage(values: Values) -> dict[str, object]:
    """Size-set sample coverage against the order size matrix.

    A size set that misses the extreme sizes hides grading problems;
    coverage counts sampled sizes and names whether both extremes of
    the ordered range were included.
    """
    ordered = positive_int(values, "ordered_sizes")
    sampled = i(values, "sampled_sizes")
    extremes = i(values, "extremes_sampled")
    if sampled < 0 or sampled > ordered or not 0 <= extremes <= 2:
        raise unusable("out_of_range", "sampled within ordered sizes; extremes within 0..2")
    return {
        "coverage_pct": pct(Decimal(sampled), Decimal(ordered)),
        "missing_sizes": ordered - sampled,
        "extremes_sampled": extremes,
        "verdict": "full" if sampled == ordered and extremes == 2 else "partial",
    }


def np_chart_limits(values: Values) -> dict[str, object]:
    """np-chart limits for defectives in fixed-size subgroups.

    Unlike the p-chart, counts stay in pieces, which is how inspectors
    actually record a subgroup; limits floor at zero.
    """
    subgroup = positive_int(values, "subgroup_size")
    defectives = i(values, "total_defectives")
    subgroups = positive_int(values, "subgroups")
    if defectives < 0 or defectives > subgroup * subgroups:
        raise unusable("out_of_range", "defectives cannot exceed inspected pieces")
    p_bar = Decimal(defectives) / Decimal(subgroup * subgroups)
    centre = Decimal(subgroup) * p_bar
    spread = Decimal(3) * (centre * (1 - p_bar)).sqrt()
    return {
        "p_bar_pct": pct(p_bar, Decimal(1)),
        "centre_line": v.quantize(centre, "0.01"),
        "upper_limit": v.quantize(centre + spread, "0.01"),
        "lower_limit": v.quantize(max(centre - spread, Decimal(0)), "0.01"),
        "verdict": "charted",
    }


def u_chart_limits(values: Values) -> dict[str, object]:
    """u-chart limits for defects per unit with varying sample sizes.

    Multiple defects per garment make the u-chart the right tool where
    a p-chart would cap at one defective per piece.
    """
    defects = i(values, "total_defects")
    units = positive_int(values, "total_units")
    sample_units = positive_int(values, "sample_units")
    if defects < 0:
        raise unusable("out_of_range", "defects cannot be negative")
    u_bar = Decimal(defects) / Decimal(units)
    spread = Decimal(3) * (u_bar / sample_units).sqrt()
    return {
        "defects_per_unit": v.quantize(u_bar, "0.0001"),
        "upper_limit": v.quantize(u_bar + spread, "0.0001"),
        "lower_limit": v.quantize(max(u_bar - spread, Decimal(0)), "0.0001"),
        "verdict": "charted",
    }


def cusum_signal(values: Values) -> dict[str, object]:
    """One-sided CUSUM signal for a sustained defect-rate shift.

    CUSUM accumulates small deviations a Shewhart chart misses; the
    signal fires when the cumulative sum crosses the decision interval.
    """
    observed = d(values, "observed_rate_pct")
    target = d(values, "target_rate_pct")
    allowance = d(values, "allowance_pct")
    prior = d(values, "prior_cusum")
    interval = positive(values, "decision_interval")
    if min(observed, target, allowance, prior) < 0:
        raise unusable("out_of_range", "rates, allowance and prior CUSUM cannot be negative")
    cusum = max(Decimal(0), prior + observed - target - allowance)
    return {
        "cusum": v.quantize(cusum, "0.01"),
        "decision_interval": v.quantize(interval, "0.01"),
        "verdict": "signal" if cusum >= interval else "in_control",
    }


def measurement_bias(values: Values) -> dict[str, object]:
    """Measurement bias and repeatability from repeated gauge readings.

    Bias is mean reading minus the reference value; spread is the range
    as a share of tolerance, the quick gauge check before a capability
    study is worth running.
    """
    reference = positive(values, "reference_value")
    mean_reading = d(values, "mean_reading")
    range_reading = d(values, "range_reading")
    tolerance = positive(values, "tolerance")
    if range_reading < 0:
        raise unusable("out_of_range", "range cannot be negative")
    bias = mean_reading - reference
    return {
        "bias": v.quantize(bias, "0.0001"),
        "bias_pct_of_tolerance": pct(abs(bias), tolerance),
        "range_pct_of_tolerance": pct(range_reading, tolerance),
        "verdict": "acceptable" if abs(bias) * 10 <= tolerance else "recalibrate",
    }


def certification_coverage(values: Values) -> dict[str, object]:
    """Certified share of a skill pool against a buyer requirement.

    Coverage counts current certificates only; the shortfall is the
    number of operators to certify before the audit, not a percentage
    to argue about.
    """
    operators = positive_int(values, "operators")
    certified = i(values, "certified_current")
    required_bp = bp_frac(values, "required_bp")
    if not 0 <= certified <= operators:
        raise unusable("out_of_range", "certified cannot exceed operators")
    required = ceil(Decimal(operators) * required_bp)
    return {
        "coverage_pct": pct(Decimal(certified), Decimal(operators)),
        "required_certified": required,
        "shortfall": max(required - certified, 0),
        "verdict": "covered" if certified >= required else "certify_more",
    }


def escape_cost(values: Values) -> dict[str, object]:
    """Expected cost of defects escaping final inspection to the buyer.

    Escapes are shipped pieces times defect rate times the share
    inspection misses; each escape is priced at chargeback plus
    replacement, which is what makes tighter AQL pay.
    """
    shipped = positive_int(values, "shipped_pieces")
    defect_bp = bp_frac(values, "defect_bp")
    detection_bp = bp_frac(values, "detection_bp")
    cost_per_escape = Decimal(positive_int(values, "cost_cents_per_escape"))
    escapes = Decimal(shipped) * defect_bp * (1 - detection_bp)
    return {
        "expected_escapes": v.quantize(escapes, "0.01"),
        "expected_cost_cents": ceil(escapes * cost_per_escape),
        "escapes_per_thousand": v.quantize(escapes / shipped * 1000, "0.01"),
        "verdict": "contained" if escapes < 1 else "escape_risk",
    }


def process_drift(values: Values) -> dict[str, object]:
    """Drift between early and late defect rates in one production run.

    A rising late rate signals tool wear or fatigue before the lot
    fails; the verdict needs both a relative and absolute move so a
    tiny base rate cannot alarm on noise.
    """
    early_defects = i(values, "early_defects")
    early_inspected = positive_int(values, "early_inspected")
    late_defects = i(values, "late_defects")
    late_inspected = positive_int(values, "late_inspected")
    if min(early_defects, late_defects) < 0:
        raise unusable("out_of_range", "defects cannot be negative")
    if early_defects > early_inspected or late_defects > late_inspected:
        raise unusable("out_of_range", "defects cannot exceed inspected")
    early_rate = Decimal(early_defects) / early_inspected * 100
    late_rate = Decimal(late_defects) / late_inspected * 100
    drift = late_rate - early_rate
    relative = v.quantize(drift / early_rate * 100, "0.01") if early_rate else None
    return {
        "early_rate_pct": v.quantize(early_rate, "0.01"),
        "late_rate_pct": v.quantize(late_rate, "0.01"),
        "drift_points": v.quantize(drift, "0.01"),
        "relative_drift_pct": relative,
        "verdict": "drifting" if drift >= 1 and (relative is None or relative >= 50) else "stable",
    }


def inspection_throughput(values: Values) -> dict[str, object]:
    """Inspectors needed for a lot at a stated inspection rate.

    AQL sample size divided by pieces per inspector-hour gives the
    crew for the available window; understaffing final inspection is
    how lots ship unexamined.
    """
    sample = positive_int(values, "sample_size")
    rate = positive(values, "pieces_per_hour")
    window_hours = positive(values, "window_hours")
    inspector_hours = Decimal(sample) / rate
    inspectors = ceil(inspector_hours / window_hours)
    return {
        "inspector_hours": v.quantize(inspector_hours, "0.01"),
        "inspectors_needed": inspectors,
        "utilisation_pct": pct(inspector_hours, Decimal(inspectors) * window_hours),
        "verdict": "staffed",
    }


QUALITY_STATS_CALCS: tuple[Calc, ...] = (
    C("p-chart-limits", "total_inspected:int total_defects:int subgroup_size:int", p_chart_limits),
    C("kappa-agreement", "observed_agreement_bp:bp expected_agreement_bp:bp", kappa_agreement),
    C("tolerance-stack", "tolerance_each_mm components:int clearance_mm", tolerance_stack),
    C(
        "aql-switching",
        "severity:text=normal consecutive_accepts:int rejects_in_last_five:int",
        aql_switching,
    ),
    C(
        "defect-severity-score",
        "inspected:int critical:int major:int minor:int",
        defect_severity_score,
    ),
    C(
        "sample-lead-time",
        "making_days:int courier_days:int review_days:int first_pass_bp:bp available_days:int",
        sample_lead_time,
    ),
    C(
        "approval-buffer",
        "days_to_cutting:int expected_approval_days:int production_window_days:int",
        approval_buffer,
    ),
    C(
        "fit-iteration-cost",
        "sample_pieces:int making_cents_per_piece:int courier_cents:int pattern_hours "
        "pattern_rate_cents_per_hour:int",
        fit_iteration_cost,
    ),
    C(
        "size-set-coverage",
        "ordered_sizes:int sampled_sizes:int extremes_sampled:int",
        size_set_coverage,
    ),
    C("np-chart-limits", "subgroup_size:int total_defectives:int subgroups:int", np_chart_limits),
    C("u-chart-limits", "total_defects:int total_units:int sample_units:int", u_chart_limits),
    C(
        "cusum-signal",
        "observed_rate_pct target_rate_pct allowance_pct prior_cusum decision_interval",
        cusum_signal,
    ),
    C("measurement-bias", "reference_value mean_reading range_reading tolerance", measurement_bias),
    C(
        "certification-coverage",
        "operators:int certified_current:int required_bp:bp=8000",
        certification_coverage,
    ),
    C(
        "escape-cost",
        "shipped_pieces:int defect_bp:bp detection_bp:bp cost_cents_per_escape:int",
        escape_cost,
    ),
    C(
        "process-drift",
        "early_defects:int early_inspected:int late_defects:int late_inspected:int",
        process_drift,
    ),
    C(
        "inspection-throughput",
        "sample_size:int pieces_per_hour window_hours",
        inspection_throughput,
    ),
)
