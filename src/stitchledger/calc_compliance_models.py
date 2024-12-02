"""Compliance arithmetic: needles, metal detection, effluent and noise.

Buyer codes of conduct audit physical controls, not intentions:
every needle accounted for, detector sensitivity proven with test
pieces, discharge loads inside consent limits, and noise dose
inside the shift limit. Each calculator states its standard model.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    d,
    decimal_list,
    grouped,
    paired_lengths,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("quality")


@C("issued:i intact_returned:i broken_complete:i broken_missing_fragment:i")
def needle_control_reconciliation(values: Values) -> dict[str, object]:
    """Reconcile issued sewing needles against every return state.

    A broken needle is only controlled when all fragments are
    recovered and matched; a missing fragment can be inside a
    garment. Unaccounted needles and missing fragments both fail
    the reconciliation, however small the count.
    """
    issued = positive_int(values, "issued")
    intact = positive_int(values, "intact_returned") if values["intact_returned"] else 0
    broken_complete = positive_int(values, "broken_complete") if values["broken_complete"] else 0
    missing_fragment = (
        positive_int(values, "broken_missing_fragment") if values["broken_missing_fragment"] else 0
    )
    accounted = intact + broken_complete + missing_fragment
    if accounted > issued:
        raise unusable("out_of_range", "returned needles cannot exceed issued needles")
    unaccounted = issued - accounted
    return {
        "issued": issued,
        "accounted": accounted,
        "unaccounted": unaccounted,
        "missing_fragments": missing_fragment,
        "reconciled_pct": pct(Decimal(accounted), Decimal(issued)),
        "verdict": "needle_control_failed"
        if unaccounted or missing_fragment
        else "needle_control_passed",
    }


@C("ferrous_mm ferrous_limit_mm nonferrous_mm nonferrous_limit_mm stainless_mm stainless_limit_mm")
def metal_detector_sensitivity(values: Values) -> dict[str, object]:
    """Test-piece sensitivity against ferrous, non-ferrous and stainless limits.

    Stainless steel is hardest to detect, so its limit is loosest;
    passing ferrous alone proves nothing about a broken stainless
    needle fragment. Margins are signed per metal so the weakest
    channel is visible before an auditor finds it.
    """
    channels = (
        ("ferrous", "ferrous_mm", "ferrous_limit_mm"),
        ("nonferrous", "nonferrous_mm", "nonferrous_limit_mm"),
        ("stainless", "stainless_mm", "stainless_limit_mm"),
    )
    margins: dict[str, Decimal] = {}
    for channel, detected_name, limit_name in channels:
        detected = positive(values, detected_name)
        limit = positive(values, limit_name)
        margins[channel] = limit - detected
    weakest = min(margins, key=lambda channel: margins[channel])
    return {
        "ferrous_margin_mm": v.quantize(margins["ferrous"], "0.01"),
        "nonferrous_margin_mm": v.quantize(margins["nonferrous"], "0.01"),
        "stainless_margin_mm": v.quantize(margins["stainless"], "0.01"),
        "weakest_channel": weakest,
        "verdict": "detector_passed" if margins[weakest] >= 0 else "detector_failed",
    }


@C(
    "flow_m3_per_day cod_mg_per_litre bod_mg_per_litre tss_mg_per_litre "
    "cod_limit_mg_per_litre bod_limit_mg_per_litre tss_limit_mg_per_litre"
)
def wastewater_discharge_load(values: Values) -> dict[str, object]:
    """Effluent pollutant loads and consent-limit exceedances.

    Concentration limits govern compliance while kilogram loads size
    the treatment plant; both are reported because dilution can pass
    a concentration limit while total load still overwhelms biology.
    Load is flow times concentration, converted to kilograms a day.
    """
    flow = positive(values, "flow_m3_per_day")
    pollutants = (
        ("cod", "cod_mg_per_litre", "cod_limit_mg_per_litre"),
        ("bod", "bod_mg_per_litre", "bod_limit_mg_per_litre"),
        ("tss", "tss_mg_per_litre", "tss_limit_mg_per_litre"),
    )
    loads: dict[str, Decimal] = {}
    exceedances: list[str] = []
    for pollutant, concentration_name, limit_name in pollutants:
        concentration = d(values, concentration_name)
        limit = positive(values, limit_name)
        loads[pollutant] = flow * concentration / 1000
        if concentration > limit:
            exceedances.append(pollutant)
    return {
        "flow_m3_per_day": v.quantize(flow),
        "cod_kg_per_day": v.quantize(loads["cod"], "0.0001"),
        "bod_kg_per_day": v.quantize(loads["bod"], "0.0001"),
        "tss_kg_per_day": v.quantize(loads["tss"], "0.0001"),
        "total_load_kg_per_day": v.quantize(sum(loads.values(), Decimal(0)), "0.0001"),
        "exceedances": ",".join(exceedances),
        "verdict": "discharge_breach" if exceedances else "discharge_compliant",
    }


@C("levels_dba:t hours:t")
def noise_exposure_dose(values: Values) -> dict[str, object]:
    """Shift noise dose and time-weighted average from level segments.

    Dose uses the five-decibel exchange rate: allowable hours halve
    for every five decibels above ninety. Segments at different
    machines add by dose, not by averaging decibels, which would
    understate the loudest hour's contribution.
    """
    levels = decimal_list(values, "levels_dba")
    segment_hours = decimal_list(values, "hours")
    segments = paired_lengths(levels, segment_hours, "levels_dba/hours")
    total_hours = sum(segment_hours, Decimal(0))
    if total_hours <= 0 or total_hours > 24:
        raise unusable("out_of_range", "hours must total a positive shift up to 24")
    dose_pct = Decimal(0)
    for slot in range(segments):
        level = float(levels[slot])
        allowable_hours = 8 / (2 ** ((level - 90) / 5))
        dose_pct += segment_hours[slot] / Decimal(str(allowable_hours)) * 100
    twa_dba = 90 + 16.61 * math.log10(float(dose_pct) / 100) if dose_pct > 0 else Decimal(0)
    return {
        "segments": segments,
        "total_hours": v.quantize(total_hours),
        "dose_pct": v.quantize(dose_pct),
        "twa_dba": v.quantize(Decimal(str(twa_dba))),
        "loudest_dba": v.quantize(max(levels)),
        "verdict": "noise_over_limit" if dose_pct > 100 else "noise_within_limit",
    }


COMPLIANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
