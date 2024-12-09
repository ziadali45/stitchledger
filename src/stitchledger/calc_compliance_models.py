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
        metal_detector_limit = positive(values, limit_name)
        margins[channel] = metal_detector_limit - detected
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
        wastewater_discharge_limit = positive(values, limit_name)
        loads[pollutant] = flow * concentration / 1000
        if concentration > wastewater_discharge_limit:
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


@C("natural_wet_bulb_c globe_c dry_bulb_c metabolic_watts solar:i=0")
def heat_stress_wbgt(values: Values) -> dict[str, object]:
    """Wet-bulb globe temperature against a workload heat limit.

    Indoor WBGT weights natural wet bulb at seventy percent; solar
    load adds globe and dry-bulb terms. Heavier metabolic work
    lowers the tolerable WBGT, so the same hall can pass for
    inspection and fail for manual fabric handling.
    """
    wet_bulb = d(values, "natural_wet_bulb_c")
    globe = d(values, "globe_c")
    dry_bulb = d(values, "dry_bulb_c")
    metabolic = positive(values, "metabolic_watts")
    solar = values["solar"]
    if solar not in (0, 1):
        raise unusable("out_of_range", "solar must be 0 indoors or 1 outdoors")
    if solar:
        wbgt = Decimal("0.7") * wet_bulb + Decimal("0.2") * globe + Decimal("0.1") * dry_bulb
    else:
        wbgt = Decimal("0.7") * wet_bulb + Decimal("0.3") * globe
    if metabolic <= 180:
        heat_stress_limit = Decimal(30)
        workload = "light"
    elif metabolic <= 300:
        heat_stress_limit = Decimal(28)
        workload = "moderate"
    elif metabolic <= 415:
        heat_stress_limit = Decimal(26)
        workload = "heavy"
    else:
        heat_stress_limit = Decimal(25)
        workload = "very_heavy"
    return {
        "wbgt_c": v.quantize(wbgt),
        "workload": workload,
        "limit_c": v.quantize(heat_stress_limit),
        "margin_c": v.quantize(heat_stress_limit - wbgt),
        "verdict": "heat_stress_risk" if wbgt > heat_stress_limit else "heat_within_limit",
    }


@C(
    "load_kg horizontal_cm vertical_cm travel_cm asymmetry_deg "
    "frequency_multiplier coupling_multiplier"
)
def ergonomic_lift_index(values: Values) -> dict[str, object]:
    """NIOSH lifting index from geometry and declared multipliers.

    Recommended weight limit starts at twenty-three kilograms and
    falls with horizontal reach, vertical displacement, travel
    distance and trunk twist. Frequency and coupling multipliers
    are declared inputs from the assessor's tables, never invented
    inside the calculator.
    """
    ergonomic_lift_load = positive(values, "load_kg")
    horizontal = positive(values, "horizontal_cm")
    vertical = d(values, "vertical_cm")
    travel = positive(values, "travel_cm")
    asymmetry = d(values, "asymmetry_deg")
    frequency = positive(values, "frequency_multiplier")
    coupling = positive(values, "coupling_multiplier")
    if frequency > 1 or coupling > 1 or asymmetry > 135:
        raise unusable(
            "out_of_range", "multipliers cannot exceed one and asymmetry cannot exceed 135"
        )
    horizontal_factor = min(Decimal(1), Decimal(25) / horizontal)
    vertical_factor = max(Decimal(0), 1 - Decimal("0.003") * abs(vertical - 75))
    distance_factor = min(Decimal(1), Decimal("0.82") + Decimal("4.5") / travel)
    asymmetry_factor = 1 - Decimal("0.0032") * asymmetry
    recommended = (
        Decimal(23)
        * horizontal_factor
        * vertical_factor
        * distance_factor
        * asymmetry_factor
        * frequency
        * coupling
    )
    if recommended <= 0:
        raise unusable("out_of_range", "lift geometry drives recommended limit to zero")
    lift_index = ergonomic_lift_load / recommended
    return {
        "horizontal_factor": v.quantize(horizontal_factor, "0.0001"),
        "vertical_factor": v.quantize(vertical_factor, "0.0001"),
        "distance_factor": v.quantize(distance_factor, "0.0001"),
        "asymmetry_factor": v.quantize(asymmetry_factor, "0.0001"),
        "recommended_limit_kg": v.quantize(recommended, "0.0001"),
        "lift_index": v.quantize(lift_index, "0.0001"),
        "verdict": "lift_unsafe" if lift_index > 1 else "lift_acceptable",
    }


@C("occupants:i exit_widths_m:t travel_distance_m max_travel_m=45 width_mm_per_person=5")
def fire_exit_capacity(values: Values) -> dict[str, object]:
    """Exit width capacity and travel distance for an occupied floor.

    Required clear width scales with occupant count at a stated
    millimetres-per-person rate; a single wide exit still fails the
    resilience test if it carries most of the width, because fire
    can block one route. Travel distance is checked separately.
    """
    occupants = positive_int(values, "occupants")
    exit_widths = decimal_list(values, "exit_widths_m")
    if any(width <= 0 for width in exit_widths):
        raise unusable("out_of_range", "exit_widths_m entries must be positive")
    travel = d(values, "travel_distance_m")
    max_travel = positive(values, "max_travel_m")
    required_width = Decimal(occupants) * d(values, "width_mm_per_person") / 1000
    provided_width = sum(exit_widths, Decimal(0))
    widest_share = max(exit_widths) / provided_width
    capacity_ok = provided_width >= required_width
    travel_ok = travel <= max_travel
    return {
        "occupants": occupants,
        "exits": len(exit_widths),
        "required_width_m": v.quantize(required_width, "0.0001"),
        "provided_width_m": v.quantize(provided_width, "0.0001"),
        "width_margin_m": v.quantize(provided_width - required_width, "0.0001"),
        "widest_exit_share_pct": pct(max(exit_widths), provided_width),
        "travel_distance_m": v.quantize(travel),
        "verdict": "egress_adequate"
        if capacity_ok and travel_ok and widest_share <= Decimal("0.7")
        else "egress_inadequate",
    }


@C("quantities_kg:t hazard_weights:t largest_container_litres bund_capacity_litres")
def chemical_storage_risk(values: Values) -> dict[str, object]:
    """Hazard-weighted chemical inventory against bund containment.

    Inventory risk weights each chemical quantity by its declared
    hazard weight, while bund capacity must hold one hundred and
    ten percent of the largest container. Either failure is named:
    a small bund under a large drum fails however tidy the store.
    """
    quantities = decimal_list(values, "quantities_kg")
    weights = decimal_list(values, "hazard_weights")
    chemicals = paired_lengths(quantities, weights, "quantities_kg/hazard_weights")
    if any(weight <= 0 for weight in weights):
        raise unusable("out_of_range", "hazard_weights entries must be positive")
    largest_container = positive(values, "largest_container_litres")
    bund_capacity = d(values, "bund_capacity_litres")
    risk_score = sum((quantities[slot] * weights[slot] for slot in range(chemicals)), Decimal(0))
    required_bund = largest_container * Decimal("1.1")
    bund_ok = bund_capacity >= required_bund
    return {
        "chemicals": chemicals,
        "total_quantity_kg": v.quantize(sum(quantities, Decimal(0))),
        "hazard_weighted_score": v.quantize(risk_score),
        "largest_container_litres": v.quantize(largest_container),
        "required_bund_litres": v.quantize(required_bund),
        "bund_margin_litres": v.quantize(bund_capacity - required_bund),
        "verdict": "storage_contained" if bund_ok else "bund_undersized",
    }


COMPLIANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
