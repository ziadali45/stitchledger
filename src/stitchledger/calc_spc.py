"""SPC and inspection arithmetic: control charts, drift, escape cost."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("quality")


@C("subgroup_size:i total_defectives:i subgroups:i")
def np_chart_limits(values: Values) -> dict[str, object]:
    """np-chart limits for defectives in fixed-size subgroups.

    Unlike the p-chart, counts stay in pieces, which is how inspectors
    actually record a subgroup; limits floor at zero.
    """
    subgroup = values.positive_int("subgroup_size")
    defectives = values.integer("total_defectives")
    subgroups = values.positive_int("subgroups")
    if defectives < 0 or defectives > subgroup * subgroups:
        raise unusable("out_of_range", "defectives cannot exceed inspected pieces")
    p_bar = Decimal(defectives) / Decimal(subgroup * subgroups)
    centre = Decimal(subgroup) * p_bar
    spread = Decimal(3) * (centre * (1 - p_bar)).sqrt()
    return verdict_payload(
        "charted",
        p_bar_pct=pct(p_bar, Decimal(1)),
        centre_line=v.quantize(centre, "0.01"),
        upper_limit=v.quantize(centre + spread, "0.01"),
        lower_limit=v.quantize(max(centre - spread, Decimal(0)), "0.01"),
    )


@C("total_defects:i total_units:i sample_units:i")
def u_chart_limits(values: Values) -> dict[str, object]:
    """u-chart limits for defects per unit with varying sample sizes.

    Multiple defects per garment make the u-chart the right tool where
    a p-chart would cap at one defective per piece.
    """
    defects = values.integer("total_defects")
    units = values.positive_int("total_units")
    sample_units = values.positive_int("sample_units")
    if defects < 0:
        raise unusable("out_of_range", "defects cannot be negative")
    u_bar = Decimal(defects) / Decimal(units)
    spread = Decimal(3) * (u_bar / sample_units).sqrt()
    return verdict_payload(
        "charted",
        defects_per_unit=v.quantize(u_bar, "0.0001"),
        upper_limit=v.quantize(u_bar + spread, "0.0001"),
        lower_limit=v.quantize(max(u_bar - spread, Decimal(0)), "0.0001"),
    )


@C("observed_rate_pct target_rate_pct allowance_pct prior_cusum decision_interval")
def cusum_signal(values: Values) -> dict[str, object]:
    """One-sided CUSUM signal for a sustained defect-rate shift.

    CUSUM accumulates small deviations a Shewhart chart misses; the
    signal fires when the cumulative sum crosses the decision interval.
    """
    observed = values.decimal("observed_rate_pct")
    target = values.decimal("target_rate_pct")
    allowance = values.decimal("allowance_pct")
    prior = values.decimal("prior_cusum")
    interval = values.positive("decision_interval")
    if min(observed, target, allowance, prior) < 0:
        raise unusable("out_of_range", "rates, allowance and prior CUSUM cannot be negative")
    cusum = max(Decimal(0), prior + observed - target - allowance)
    return verdict_payload(
        "signal" if cusum >= interval else "in_control",
        cusum=v.quantize(cusum, "0.01"),
        decision_interval=v.quantize(interval, "0.01"),
    )


@C("reference_value mean_reading range_reading tolerance")
def measurement_bias(values: Values) -> dict[str, object]:
    """Measurement bias and repeatability from repeated gauge readings.

    Bias is mean reading minus the reference value; spread is the range
    as a share of tolerance, the quick gauge check before a capability
    study is worth running.
    """
    reference = values.positive("reference_value")
    mean_reading = values.decimal("mean_reading")
    range_reading = values.decimal("range_reading")
    tolerance = values.positive("tolerance")
    if range_reading < 0:
        raise unusable("out_of_range", "range cannot be negative")
    bias = mean_reading - reference
    return verdict_payload(
        "acceptable" if abs(bias) * 10 <= tolerance else "recalibrate",
        bias=v.quantize(bias, "0.0001"),
        bias_pct_of_tolerance=pct(abs(bias), tolerance),
        range_pct_of_tolerance=pct(range_reading, tolerance),
    )


@C("operators:i certified_current:i required_bp:bp=8000")
def certification_coverage(values: Values) -> dict[str, object]:
    """Certified share of a skill pool against a buyer requirement.

    Coverage counts current certificates only; the shortfall is the
    number of operators to certify before the audit, not a percentage
    to argue about.
    """
    certification_coverage_operators = values.positive_int("operators")
    certified = values.integer("certified_current")
    required_bp = values.bp_frac("required_bp")
    if not 0 <= certified <= certification_coverage_operators:
        raise unusable("out_of_range", "certified cannot exceed operators")
    required = ceil(Decimal(certification_coverage_operators) * required_bp)
    return verdict_payload(
        "covered" if certified >= required else "certify_more",
        coverage_pct=pct(Decimal(certified), Decimal(certification_coverage_operators)),
        required_certified=required,
        shortfall=max(required - certified, 0),
    )


@C("sample_size:i pieces_per_hour window_hours")
def inspection_throughput(values: Values) -> dict[str, object]:
    """Inspectors needed for a lot at a stated inspection rate.

    AQL sample size divided by pieces per inspector-hour gives the
    crew for the available window; understaffing final inspection is
    how lots ship unexamined.
    """
    sample = values.positive_int("sample_size")
    inspection_throughput_rate = values.positive("pieces_per_hour")
    window_hours = values.positive("window_hours")
    inspector_hours = Decimal(sample) / inspection_throughput_rate
    inspectors = ceil(inspector_hours / window_hours)
    return verdict_payload(
        "staffed",
        inspector_hours=v.quantize(inspector_hours, "0.01"),
        inspectors_needed=inspectors,
        utilisation_pct=pct(inspector_hours, Decimal(inspectors) * window_hours),
    )


@C("shipped_pieces:i defect_bp:bp detection_bp:bp cost_cents_per_escape:i")
def escape_cost(values: Values) -> dict[str, object]:
    """Expected cost of defects escaping final inspection to the buyer.

    Escapes are shipped pieces times defect rate times the share
    inspection misses; each escape is priced at chargeback plus
    replacement, which is what makes tighter AQL pay.
    """
    shipped = values.positive_int("shipped_pieces")
    defect_bp = values.bp_frac("defect_bp")
    detection_bp = values.bp_frac("detection_bp")
    cost_per_escape = Decimal(values.positive_int("cost_cents_per_escape"))
    escapes = Decimal(shipped) * defect_bp * (1 - detection_bp)
    return verdict_payload(
        "contained" if escapes < 1 else "escape_risk",
        expected_escapes=v.quantize(escapes, "0.01"),
        expected_cost_cents=ceil(escapes * cost_per_escape),
        escapes_per_thousand=v.quantize(escapes / shipped * 1000, "0.01"),
    )


@C("early_defects:i early_inspected:i late_defects:i late_inspected:i")
def process_drift(values: Values) -> dict[str, object]:
    """Drift between early and late defect rates in one production run.

    A rising late rate signals tool wear or fatigue before the lot
    fails; the verdict needs both a relative and absolute move so a
    tiny base rate cannot alarm on noise.
    """
    early_defects = values.integer("early_defects")
    early_inspected = values.positive_int("early_inspected")
    late_defects = values.integer("late_defects")
    late_inspected = values.positive_int("late_inspected")
    if min(early_defects, late_defects) < 0:
        raise unusable("out_of_range", "defects cannot be negative")
    if early_defects > early_inspected or late_defects > late_inspected:
        raise unusable("out_of_range", "defects cannot exceed inspected")
    early_rate = Decimal(early_defects) / early_inspected * 100
    late_rate = Decimal(late_defects) / late_inspected * 100
    drift = late_rate - early_rate
    relative = v.quantize(drift / early_rate * 100, "0.01") if early_rate else None
    return verdict_payload(
        "drifting" if drift >= 1 and (relative is None or relative >= 50) else "stable",
        early_rate_pct=v.quantize(early_rate, "0.01"),
        late_rate_pct=v.quantize(late_rate, "0.01"),
        drift_points=v.quantize(drift, "0.01"),
        relative_drift_pct=relative,
    )


@C("total_defects:i worst_bundle_defects:i worst_bundle_pieces:i total_pieces:i")
def defect_clustering(values: Values) -> dict[str, object]:
    """Whether defects cluster in a few bundles or spread evenly.

    Clustered defects point at one operator, machine or fabric lot;
    the share in the worst bundles against their piece share is the
    signal, stated as a concentration ratio.
    """
    total_defects = values.positive_int("total_defects")
    worst_defects = values.integer("worst_bundle_defects")
    worst_pieces = values.positive_int("worst_bundle_pieces")
    total_pieces = values.positive_int("total_pieces")
    if not 0 <= worst_defects <= total_defects or worst_pieces > total_pieces:
        raise unusable("out_of_range", "worst bundle cannot exceed totals")
    defect_share = Decimal(worst_defects) / total_defects
    piece_share = Decimal(worst_pieces) / total_pieces
    ratio = defect_share / piece_share if piece_share else Decimal(0)
    return verdict_payload(
        "clustered" if ratio >= 2 else "spread",
        defect_share_pct=pct(Decimal(worst_defects), Decimal(total_defects)),
        piece_share_pct=pct(Decimal(worst_pieces), Decimal(total_pieces)),
        concentration_ratio=v.quantize(ratio, "0.01"),
    )


SPC_CALCS: tuple[Calc, ...] = C.calcs
