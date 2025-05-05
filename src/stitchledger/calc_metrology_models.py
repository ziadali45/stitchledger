"""Metrology arithmetic: measurement systems behind garment QC.

AQL verdicts are only as good as the tape, scale and gauge
behind them. These calculators state gauge repeatability,
measurement uncertainty budgets, calibration intervals and
tolerance consumption so inspection numbers carry their error.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("repeatability_sd process_sd")
def gauge_repeatability_share(values: Values) -> CalcResult:
    """Gauge repeatability as share of total process variation.

    Repeatability variance over total variance states how much
    observed spread is the gauge, not the garment; above a
    tenth, measurement improvement beats process work.
    """
    repeat_sd = values.positive("repeatability_sd")
    process_sd = values.positive("process_sd")
    total_var = repeat_sd**2 + process_sd**2
    share = repeat_sd**2 / total_var
    return "gauge_noisy" if share > Decimal("0.1") else "gauge_quiet", {
        "gauge_share_pct": v.quantize(share * 100),
        "total_sd": v.quantize(total_var.sqrt(), "0.0001"),
        "repeatability_sd": v.quantize(repeat_sd, "0.0001"),
    }


@C("uncertainty tolerance_width")
def measurement_uncertainty_budget(values: Values) -> CalcResult:
    """Measurement uncertainty as share of tolerance width.

    Uncertainty over tolerance width is the guard band a
    verdict needs; above a quarter, borderline garments are
    decided by the instrument, not the specification.
    """
    uncertainty = values.positive("uncertainty")
    tolerance = values.positive("tolerance_width")
    share = uncertainty / tolerance
    return "uncertainty_wide" if share > Decimal("0.25") else "uncertainty_held", {
        "uncertainty_share_pct": v.quantize(share * 100),
        "guard_band": v.quantize(uncertainty, "0.0001"),
        "usable_tolerance": v.quantize(tolerance - 2 * uncertainty, "0.0001"),
    }


@C("instruments:i interval_days:i calibration_minutes")
def calibration_workload(values: Values) -> CalcResult:
    """Calibration workload hours per year for an instrument fleet.

    Instruments times calibrations per year times minutes is
    metrology labour; stated annually it budgets the lab
    instead of discovering overdue gauges at audit.
    """
    instrument_count = values.positive_int("instruments")
    interval_days = values.positive_int("interval_days")
    minutes_each = values.positive("calibration_minutes")
    per_year = Decimal(365) / interval_days
    total_minutes = Decimal(instrument_count) * per_year * minutes_each
    return "calibration_heavy" if total_minutes > 6000 else "calibration_held", {
        "calibrations_per_year": v.quantize(per_year * instrument_count),
        "labour_hours_per_year": v.quantize(total_minutes / 60),
        "instruments": instrument_count,
    }


@C("measured tolerance_low tolerance_high")
def tolerance_consumption(values: Values) -> CalcResult:
    """Where a measurement sits inside its tolerance band.

    Position between low and high limits as percentage states
    margin to each edge; near an edge, process drift becomes
    rejection, which the verdict names before it happens.
    """
    measured = values.decimal("measured")
    low = values.decimal("tolerance_low")
    high = values.decimal("tolerance_high")
    if high <= low:
        raise out_of_range("tolerance_high must exceed tolerance_low", field="tolerance_high")
    position = (measured - low) / (high - low)
    verdict = (
        "outside_tolerance"
        if position < 0 or position > 1
        else ("near_edge" if position < Decimal("0.1") or position > Decimal("0.9") else "centred")
    )
    return verdict, {
        "position_pct": v.quantize(position * 100),
        "margin_to_low": v.quantize(measured - low, "0.0001"),
        "margin_to_high": v.quantize(high - measured, "0.0001"),
    }


@C("sample_sd sample_size:i")
def mean_measurement_error(values: Values) -> CalcResult:
    """Standard error of a measurement mean at stated sample size.

    Sample standard deviation over root sample size states how
    far the reported mean may sit from truth; it prices larger
    samples against tighter decisions in one figure.
    """
    sample_sd = values.positive("sample_sd")
    sample_size = values.positive_int("sample_size")
    standard_error = sample_sd / Decimal(sample_size).sqrt()
    return "error_wide" if standard_error > sample_sd / 2 else "error_held", {
        "standard_error": v.quantize(standard_error, "0.0001"),
        "margin_95": v.quantize(standard_error * 2, "0.0001"),
        "sample_size": sample_size,
    }


@C("resolution tolerance_width")
def instrument_resolution_adequacy(values: Values) -> CalcResult:
    """Instrument resolution against tolerance width, ten-to-one rule.

    Tolerance over resolution states discrimination ratio;
    below ten, the instrument rounds garments across the
    limit, and no inspection plan repairs that.
    """
    resolution = values.positive("resolution")
    tolerance = values.positive("tolerance_width")
    ratio = tolerance / resolution
    return "resolution_coarse" if ratio < 10 else "resolution_adequate", {
        "discrimination_ratio": v.quantize(ratio),
        "resolution": v.quantize(resolution, "0.0001"),
        "tolerance_width": v.quantize(tolerance, "0.0001"),
    }


@C("bias tolerance_width")
def measurement_bias_share(values: Values) -> CalcResult:
    """Systematic measurement bias as share of tolerance width.

    Bias shifts every verdict one way; as share of tolerance
    it states how much of the specification the instrument
    consumes before any garment is measured.
    """
    bias = values.decimal("bias")
    tolerance = values.positive("tolerance_width")
    share = abs(bias) / tolerance
    return "bias_large" if share > Decimal("0.1") else "bias_small", {
        "bias_share_pct": v.quantize(share * 100),
        "bias": v.quantize(bias, "0.0001"),
        "tolerance_width": v.quantize(tolerance, "0.0001"),
    }


@C("operators:i parts:i trials:i minutes_per_measurement")
def gauge_study_workload(values: Values) -> CalcResult:
    """Gauge R&R study workload from operators, parts and trials.

    Operators times parts times trials is measurements the
    study consumes; labour hours stated plainly stop studies
    being designed larger than the lab can run.
    """
    operator_count = values.positive_int("operators")
    part_count = values.positive_int("parts")
    trial_count = values.positive_int("trials")
    minutes_each = values.positive("minutes_per_measurement")
    measurements = operator_count * part_count * trial_count
    return "study_large" if measurements > 200 else "study_standard", {
        "measurements": measurements,
        "labour_hours": v.quantize(Decimal(measurements) * minutes_each / 60),
        "measurements_per_operator": part_count * trial_count,
    }


@C("drift_per_month tolerance_width months:i")
def instrument_drift_projection(values: Values) -> CalcResult:
    """Projected instrument drift over months against tolerance.

    Drift accumulated to next calibration as share of
    tolerance states whether the interval is safe or the
    gauge spends its last month lying.
    """
    drift = values.positive("drift_per_month")
    tolerance = values.positive("tolerance_width")
    month_count = values.positive_int("months")
    total_drift = drift * month_count
    share = total_drift / tolerance
    return "drift_over" if share > Decimal("0.25") else "drift_held", {
        "total_drift": v.quantize(total_drift, "0.0001"),
        "drift_share_pct": v.quantize(share * 100),
        "months_to_quarter_tolerance": ceil(tolerance / 4 / drift),
    }


@C("spec_low spec_high process_mean process_sd")
def process_capability_index(values: Values) -> CalcResult:
    """Process capability Cpk from specification and process spread.

    Distance from mean to nearest limit over three standard
    deviations is Cpk; below 1.33 the process makes defects
    by design, however hard inspection works.
    """
    low = values.decimal("spec_low")
    high = values.decimal("spec_high")
    mean = values.decimal("process_mean")
    sd = values.positive("process_sd")
    if high <= low:
        raise out_of_range("spec_high must exceed spec_low", field="spec_high")
    cpk = min((high - mean) / (3 * sd), (mean - low) / (3 * sd))
    cp = (high - low) / (6 * sd)
    return "capable" if cpk >= Decimal("1.33") else "not_capable", {
        "cpk": v.quantize(cpk, "0.0001"),
        "cp": v.quantize(cp, "0.0001"),
        "centring_offset": v.quantize(mean - (low + high) / 2, "0.0001"),
    }


@C("defects:i units:i opportunities_per_unit:i")
def defects_per_million_opportunities(values: Values) -> CalcResult:
    """Defects per million opportunities from counts and chances.

    Defects over units times opportunities, scaled to a
    million, is DPMO; stated beside defects per unit it keeps
    complex garments comparable with simple ones.
    """
    defect_count = values.positive_int("defects")
    unit_count = values.positive_int("units")
    opportunities = values.positive_int("opportunities_per_unit")
    dpmo = Decimal(defect_count) * 1000000 / (unit_count * opportunities)
    return "dpmo_high" if dpmo > 10000 else "dpmo_held", {
        "dpmo": v.quantize(dpmo),
        "defects_per_unit": v.quantize(Decimal(defect_count) / unit_count, "0.0001"),
        "opportunities": unit_count * opportunities,
    }


@C("first_pass:i total:i")
def first_pass_yield_rate(values: Values) -> CalcResult:
    """First-pass yield share and rework load implied by it.

    Units passing without rework over total states hidden
    factory size; rework units beside it price the yield
    gap in pieces, not percentages alone.
    """
    first_pass = values.positive_int("first_pass")
    total = values.positive_int("total")
    if first_pass > total:
        raise out_of_range("first_pass cannot exceed total", field="first_pass")
    share = Decimal(first_pass) / total
    return "yield_low" if share < Decimal("0.9") else "yield_held", {
        "first_pass_yield_pct": v.quantize(share * 100),
        "rework_units": total - first_pass,
        "total_units": total,
    }


METROLOGY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
