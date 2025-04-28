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


ERGONOMICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
