"""Ergonomics arithmetic: workstation fit behind sewing output.

Operators produce at the pace their workstation allows. These
calculators state repetition load, reach envelope, lighting
adequacy, rest-break ratios and seated posture load so line
design carries numbers beside SMV.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("repetitions_per_minute:i shift_minutes:i")
def repetition_load_per_shift(values: Values) -> CalcResult:
    """Repetitions per shift at a stated per-minute rate.

    Rate times shift minutes states total repetition exposure;
    against ten thousand, job rotation stops being a poster
    and becomes a schedule requirement.
    """
    rate = values.positive_int("repetitions_per_minute")
    shift_minutes = values.positive_int("shift_minutes")
    total = rate * shift_minutes
    return "repetition_high" if total > 10000 else "repetition_held", {
        "repetitions_per_shift": total,
        "repetitions_per_hour": rate * 60,
        "shift_minutes": shift_minutes,
    }


@C("reach_cm comfortable_reach_cm")
def reach_envelope_share(values: Values) -> CalcResult:
    """Work reach as share of comfortable reach envelope.

    Required over comfortable reach states stretch load;
    beyond the envelope, every cycle borrows from shoulders,
    which the verdict names before injury reports do.
    """
    reach = values.positive("reach_cm")
    comfortable = values.positive("comfortable_reach_cm")
    share = reach / comfortable
    return "reach_stretched" if share > 1 else "reach_held", {
        "reach_share_pct": v.quantize(share * 100),
        "excess_cm": v.quantize(max(reach - comfortable, Decimal(0))),
        "comfortable_reach_cm": v.quantize(comfortable),
    }


@C("lux_level target_lux")
def lighting_adequacy_ratio(values: Values) -> CalcResult:
    """Workstation lighting against a stated lux target.

    Measured over target lux states visual-task adequacy;
    inspection under dim light manufactures escapes, so the
    ratio belongs beside defect data.
    """
    lux = values.positive("lux_level")
    target = values.positive("target_lux")
    share = lux / target
    return "lighting_dim" if share < Decimal("0.8") else "lighting_held", {
        "adequacy_pct": v.quantize(share * 100),
        "shortfall_lux": v.quantize(max(target - lux, Decimal(0))),
        "lux_level": v.quantize(lux),
    }


@C("break_minutes:i shift_minutes:i")
def rest_break_ratio(values: Values) -> CalcResult:
    """Rest-break share of shift minutes against a floor.

    Break over shift minutes states recovery provision; below
    a tenth, fatigue curves in hourly output have a cause
    that supervision cannot shout away.
    """
    break_minutes = values.positive_int("break_minutes")
    shift_minutes = values.positive_int("shift_minutes")
    if break_minutes > shift_minutes:
        raise out_of_range("break_minutes cannot exceed shift_minutes", field="break_minutes")
    share = Decimal(break_minutes) / shift_minutes
    return "breaks_thin" if share < Decimal("0.1") else "breaks_held", {
        "break_share_pct": v.quantize(share * 100),
        "work_minutes": shift_minutes - break_minutes,
        "break_minutes": break_minutes,
    }


@C("seated_hours shift_hours")
def seated_posture_share(values: Values) -> CalcResult:
    """Seated share of shift hours for posture rotation planning.

    Seated over shift hours states static-posture load; near
    a full shift seated, standing rotation or sit-stand
    benches are the intervention, not exhortation.
    """
    seated = values.positive("seated_hours")
    shift = values.positive("shift_hours")
    if seated > shift:
        raise out_of_range("seated_hours cannot exceed shift_hours", field="seated_hours")
    share = seated / shift
    return "seated_long" if share > Decimal("0.85") else "seated_held", {
        "seated_share_pct": v.quantize(share * 100),
        "standing_hours": v.quantize(shift - seated),
        "seated_hours": v.quantize(seated),
    }


@C("load_kg lifts_per_hour:i")
def manual_handling_load(values: Values) -> CalcResult:
    """Manual handling load per hour from lift weight and rate.

    Kilograms times lifts per hour states cumulative load;
    against a tonne an hour, trolleys and lift tables stop
    being capital requests and become arithmetic.
    """
    load_kg = values.positive("load_kg")
    lifts = values.positive_int("lifts_per_hour")
    hourly_kg = load_kg * lifts
    return "handling_heavy" if hourly_kg > 1000 else "handling_held", {
        "kg_per_hour": v.quantize(hourly_kg),
        "tonnes_per_shift": v.quantize(hourly_kg * 8 / 1000),
        "lifts_per_hour": lifts,
    }


@C("noise_db exposure_hours")
def noise_dose_share(values: Values) -> CalcResult:
    """Noise dose share from level and exposure hours, 85 dB base.

    Each 3 dB above 85 halves allowed time; dose share states
    hearing-conservation need beside the meter reading, not
    after audiometry finds the damage.
    """
    noise_db = values.positive("noise_db")
    exposure_hours = values.positive("exposure_hours")
    allowed_hours = Decimal(8) / (Decimal(2) ** ((noise_db - 85) / 3))
    dose_share = exposure_hours / allowed_hours
    return "noise_over" if dose_share > 1 else "noise_held", {
        "dose_pct": v.quantize(dose_share * 100),
        "allowed_hours": v.quantize(allowed_hours),
        "exposure_hours": v.quantize(exposure_hours),
    }


@C("temperature_c humidity_bp:bp")
def heat_stress_index(values: Values) -> CalcResult:
    """Heat stress index from temperature and humidity share.

    Temperature adjusted by humidity states effective heat
    load; above thirty, work-rest cycles and water provision
    are production planning, not welfare extras.
    """
    temperature = values.positive("temperature_c")
    humidity_share = values.bp_frac("humidity_bp")
    index = temperature + humidity_share * 5
    return "heat_high" if index > 35 else "heat_held", {
        "heat_index_c": v.quantize(index),
        "temperature_c": v.quantize(temperature),
        "humidity_pct": v.quantize(humidity_share * 100),
    }


@C("bench_height_cm elbow_height_cm")
def bench_height_fit(values: Values) -> CalcResult:
    """Bench height fit against operator elbow height.

    Bench minus elbow height states posture offset; beyond
    five centimetres either way, shoulder or back load is
    built into every cycle at that station.
    """
    bench = values.positive("bench_height_cm")
    elbow = values.positive("elbow_height_cm")
    offset = bench - elbow
    return "bench_misfit" if abs(offset) > 5 else "bench_fitted", {
        "offset_cm": v.quantize(offset),
        "bench_height_cm": v.quantize(bench),
        "elbow_height_cm": v.quantize(elbow),
    }


@C("pedal_cycles_per_minute:i shift_minutes:i")
def pedal_cycle_load(values: Values) -> CalcResult:
    """Pedal cycles per shift at a stated per-minute rate.

    Rate times shift minutes states lower-limb repetition;
    beside hand repetition it completes the workstation load
    picture SMV alone never shows.
    """
    rate = values.positive_int("pedal_cycles_per_minute")
    shift_minutes = values.positive_int("shift_minutes")
    total = rate * shift_minutes
    return "pedal_heavy" if total > 8000 else "pedal_held", {
        "cycles_per_shift": total,
        "cycles_per_hour": rate * 60,
        "shift_minutes": shift_minutes,
    }


@C("eye_distance_cm target_distance_cm")
def visual_distance_fit(values: Values) -> CalcResult:
    """Viewing distance fit against a stated target distance.

    Actual over target distance states eye-strain load for
    inspection tasks; too close for too long is a defect
    escape cause with a simple physical fix.
    """
    distance = values.positive("eye_distance_cm")
    target = values.positive("target_distance_cm")
    share = distance / target
    return "distance_close" if share < Decimal("0.8") else "distance_held", {
        "distance_share_pct": v.quantize(share * 100),
        "eye_distance_cm": v.quantize(distance),
        "target_distance_cm": v.quantize(target),
    }


@C("rotation_stations:i operators:i shift_minutes:i")
def job_rotation_coverage(values: Values) -> CalcResult:
    """Job rotation minutes per station for an operator group.

    Shift minutes over rotation stations states exposure per
    task before rotation; operators beside it shows whether
    rotation is staffed or merely scheduled.
    """
    station_count = values.positive_int("rotation_stations")
    operator_count = values.positive_int("operators")
    shift_minutes = values.positive_int("shift_minutes")
    minutes_each = Decimal(shift_minutes) / station_count
    return "rotation_thin" if operator_count < station_count else "rotation_held", {
        "minutes_per_station": v.quantize(minutes_each),
        "stations": station_count,
        "operators": operator_count,
    }


ERGONOMICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
