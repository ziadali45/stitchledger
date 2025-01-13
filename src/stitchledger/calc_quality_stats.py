"""Statistical quality arithmetic: control limits, agreement and severity."""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_spc import SPC_CALCS
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("quality")


@C("total_inspected:i total_defects:i subgroup_size:i")
def p_chart_limits(values: Values) -> dict[str, object]:
    """Three-sigma control limits for a defect proportion p-chart.

    The centre line is the pooled defect rate; limits widen for small
    subgroups, which is why a single bad hour in a small sample is not
    automatically a special cause. The lower limit floors at zero.
    """
    inspected = values.integer("total_inspected")
    defects = values.integer("total_defects")
    subgroup = values.integer("subgroup_size")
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


@C("observed_agreement_bp:bp expected_agreement_bp:bp")
def kappa_agreement(values: Values) -> dict[str, object]:
    """Cohen's kappa for two inspectors grading the same pieces.

    Raw agreement flatters when most pieces pass; kappa discounts the
    agreement expected by chance from each inspector's pass rate, so
    0.60 is the usual floor for trusting inline grading calls.
    """
    observed = Decimal(values.integer("observed_agreement_bp")) / 10000
    expected = Decimal(values.integer("expected_agreement_bp")) / 10000
    if expected >= 1:
        raise unusable(
            "out_of_range",
            "expected_agreement_bp must be below 10000",
            field="expected_agreement_bp",
        )
    kappa = (observed - expected) / (1 - expected)
    if kappa >= Decimal("0.80"):
        kappa_agreement_verdict = "almost_perfect"
    elif kappa >= Decimal("0.60"):
        kappa_agreement_verdict = "substantial"
    elif kappa >= Decimal("0.40"):
        kappa_agreement_verdict = "moderate"
    elif kappa >= 0:
        kappa_agreement_verdict = "fair_or_slight"
    else:
        kappa_agreement_verdict = "worse_than_chance"
    return verdict_payload(
        kappa_agreement_verdict,
        kappa=v.quantize(kappa, "0.0001"),
        observed_agreement_pct=pct(observed, Decimal(1)),
        expected_agreement_pct=pct(expected, Decimal(1)),
    )


@C("tolerance_each_mm components:i clearance_mm")
def tolerance_stack(values: Values) -> dict[str, object]:
    """Worst-case and root-sum-square stack of equal tolerances.

    Pattern pieces that each vary by the stated tolerance stack
    linearly in the worst case but only with the square root of the
    component count statistically; clearance must cover the basis
    the buyer actually inspects against.
    """
    each = values.positive("tolerance_each_mm")
    components = values.positive_int("components")
    clearance = values.decimal("clearance_mm")
    worst = each * components
    rss = each * Decimal(str(math.sqrt(components)))
    return verdict_payload(
        "fits_worst_case"
        if clearance >= worst
        else "fits_statistically"
        if clearance >= rss
        else "interference",
        worst_case_mm=v.quantize(worst, "0.0001"),
        rss_mm=v.quantize(rss, "0.0001"),
        clearance_mm=v.quantize(clearance, "0.0001"),
        worst_case_margin_mm=v.quantize(clearance - worst, "0.0001"),
        rss_margin_mm=v.quantize(clearance - rss, "0.0001"),
    )


@C("severity:t=normal consecutive_accepts:i rejects_in_last_five:i")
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
    accepts = values.integer("consecutive_accepts")
    rejects = values.integer("rejects_in_last_five")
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


@C("inspected:i critical:i major:i minor:i")
def defect_severity_score(values: Values) -> dict[str, object]:
    """Weighted defect score per hundred inspected pieces.

    Critical defects weigh ten, major three, minor one, so a single
    critical defect cannot hide inside a low raw defect count.
    """
    inspected = Decimal(values.positive_int("inspected"))
    critical = values.integer("critical")
    major = values.integer("major")
    minor = values.integer("minor")
    if min(critical, major, minor) < 0:
        raise unusable("out_of_range", "defect counts cannot be negative")
    weighted = Decimal(critical * 10 + major * 3 + minor)
    defect_severity_score = weighted / inspected * 100
    defect_severity_verdict = (
        "critical_present"
        if critical
        else "major_only"
        if major
        else "minor_only"
        if minor
        else "clean"
    )
    return verdict_payload(
        defect_severity_verdict,
        weighted_defects=int(weighted),
        score_per_hundred=v.quantize(defect_severity_score),
        defects_per_hundred=v.quantize(Decimal(critical + major + minor) / inspected * 100),
    )


@C("making_days:i courier_days:i review_days:i first_pass_bp:bp available_days:i")
def sample_lead_time(values: Values) -> dict[str, object]:
    """Approval lead time across expected sample rounds.

    Each round costs making days plus courier plus buyer review; the
    expected rounds (from the historical first-pass approval rate)
    decide whether sampling fits before the fabric booking deadline.
    """
    making = values.positive_int("making_days")
    courier = values.integer("courier_days")
    review = values.positive_int("review_days")
    first_pass_bp = values.integer("first_pass_bp")
    available = values.integer("available_days")
    if courier < 0 or available < 0 or not 0 < first_pass_bp <= 10_000:
        raise unusable("out_of_range", "days cannot be negative; first_pass_bp within 1..10000")
    per_round = making + courier + review
    expected_rounds = Decimal(10_000) / Decimal(first_pass_bp)
    expected_days = Decimal(per_round) * expected_rounds
    return verdict_payload(
        "fits" if ceil(expected_days) <= available else "overruns",
        days_per_round=per_round,
        expected_rounds=v.quantize(expected_rounds, "0.01"),
        expected_days=ceil(expected_days),
        slack_days=available - ceil(expected_days),
    )


@C("days_to_cutting:i expected_approval_days:i production_window_days:i")
def approval_buffer(values: Values) -> dict[str, object]:
    """Buffer between PP approval and the cutting start date.

    Cutting cannot wait for approval, so the buffer is stated in days
    and as a share of the remaining production window; a negative
    buffer means the order is already planned to cut unapproved.
    """
    days_to_cutting = values.integer("days_to_cutting")
    approval_days = values.positive_int("expected_approval_days")
    production_window = values.positive_int("production_window_days")
    buffer_days = days_to_cutting - approval_days
    return verdict_payload(
        "safe" if buffer_days >= 3 else ("tight" if buffer_days >= 0 else "cutting_at_risk"),
        buffer_days=buffer_days,
        buffer_pct_of_window=pct(Decimal(buffer_days), Decimal(production_window)),
    )


@C(
    "sample_pieces:i making_cents_per_piece:i courier_cents:i pattern_hours "
    "pattern_rate_cents_per_hour:i"
)
def fit_iteration_cost(values: Values) -> dict[str, object]:
    """Cost of one fit iteration: sample making, courier and pattern work.

    Charged against the style development budget so a fourth fit round
    is a priced decision, not a free resubmission.
    """
    fit_iteration_pieces = values.positive_int("sample_pieces")
    making_cents = Decimal(values.positive_int("making_cents_per_piece"))
    courier_cents = Decimal(values.integer("courier_cents"))
    pattern_hours = values.decimal("pattern_hours")
    pattern_rate = Decimal(values.positive_int("pattern_rate_cents_per_hour"))
    if courier_cents < 0 or pattern_hours < 0:
        raise unusable("out_of_range", "courier and pattern hours cannot be negative")
    making = making_cents * fit_iteration_pieces
    pattern = pattern_hours * pattern_rate
    fit_iteration_total = making + courier_cents + pattern
    return verdict_payload(
        "priced",
        making_cents=ceil(making),
        courier_cents=ceil(courier_cents),
        pattern_cents=ceil(pattern),
        total_cents=ceil(fit_iteration_total),
        total_usd=v.format_money(ceil(fit_iteration_total)),
    )


@C("ordered_sizes:i sampled_sizes:i extremes_sampled:i")
def size_set_coverage(values: Values) -> dict[str, object]:
    """Size-set sample coverage against the order size matrix.

    A size set that misses the extreme sizes hides grading problems;
    coverage counts sampled sizes and names whether both extremes of
    the ordered range were included.
    """
    ordered = values.positive_int("ordered_sizes")
    sampled = values.integer("sampled_sizes")
    extremes = values.integer("extremes_sampled")
    if sampled < 0 or sampled > ordered or not 0 <= extremes <= 2:
        raise unusable("out_of_range", "sampled within ordered sizes; extremes within 0..2")
    return verdict_payload(
        "full" if sampled == ordered and extremes == 2 else "partial",
        coverage_pct=pct(Decimal(sampled), Decimal(ordered)),
        missing_sizes=ordered - sampled,
        extremes_sampled=extremes,
    )


QUALITY_STATS_CALCS: tuple[Calc, ...] = C.calcs + SPC_CALCS
