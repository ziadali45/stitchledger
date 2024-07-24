"""SPC and inspection arithmetic: control charts, drift, escape cost."""

from __future__ import annotations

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


def defect_clustering(values: Values) -> dict[str, object]:
    """Whether defects cluster in a few bundles or spread evenly.

    Clustered defects point at one operator, machine or fabric lot;
    the share in the worst bundles against their piece share is the
    signal, stated as a concentration ratio.
    """
    total_defects = positive_int(values, "total_defects")
    worst_defects = i(values, "worst_bundle_defects")
    worst_pieces = positive_int(values, "worst_bundle_pieces")
    total_pieces = positive_int(values, "total_pieces")
    if not 0 <= worst_defects <= total_defects or worst_pieces > total_pieces:
        raise unusable("out_of_range", "worst bundle cannot exceed totals")
    defect_share = Decimal(worst_defects) / total_defects
    piece_share = Decimal(worst_pieces) / total_pieces
    ratio = defect_share / piece_share if piece_share else Decimal(0)
    return {
        "defect_share_pct": pct(Decimal(worst_defects), Decimal(total_defects)),
        "piece_share_pct": pct(Decimal(worst_pieces), Decimal(total_pieces)),
        "concentration_ratio": v.quantize(ratio, "0.01"),
        "verdict": "clustered" if ratio >= 2 else "spread",
    }


SPC_CALCS: tuple[Calc, ...] = (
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
    C(
        "defect-clustering",
        "total_defects:int worst_bundle_defects:int worst_bundle_pieces:int total_pieces:int",
        defect_clustering,
    ),
)
