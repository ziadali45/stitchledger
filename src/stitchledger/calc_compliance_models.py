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
from stitchledger.engine import Calc, CalcResult, Values, grouped, paired_lengths, pct
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("issued:i intact_returned:i broken_complete:i broken_missing_fragment:i")
def needle_control_reconciliation(values: Values) -> CalcResult:
    """Reconcile issued sewing needles against every return state.

    A broken needle is only controlled when all fragments are
    recovered and matched; a missing fragment can be inside a
    garment. Unaccounted needles and missing fragments both fail
    the reconciliation, however small the count.
    """
    issued = values.positive_int("issued")
    intact = values.positive_int("intact_returned") if values["intact_returned"] else 0
    broken_complete = values.positive_int("broken_complete") if values["broken_complete"] else 0
    missing_fragment = (
        values.positive_int("broken_missing_fragment") if values["broken_missing_fragment"] else 0
    )
    accounted = intact + broken_complete + missing_fragment
    if accounted > issued:
        raise out_of_range("returned needles cannot exceed issued needles")
    unaccounted = issued - accounted
    return (
        "needle_control_failed" if unaccounted or missing_fragment else "needle_control_passed",
        {
            "issued": issued,
            "accounted": accounted,
            "unaccounted": unaccounted,
            "missing_fragments": missing_fragment,
            "reconciled_pct": pct(Decimal(accounted), Decimal(issued)),
        },
    )


@C("ferrous_mm ferrous_limit_mm nonferrous_mm nonferrous_limit_mm stainless_mm stainless_limit_mm")
def metal_detector_sensitivity(values: Values) -> CalcResult:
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
        detected = values.positive(detected_name)
        metal_detector_limit = values.positive(limit_name)
        margins[channel] = metal_detector_limit - detected
    weakest = min(margins, key=lambda channel: margins[channel])
    return "detector_passed" if margins[weakest] >= 0 else "detector_failed", {
        "ferrous_margin_mm": v.quantize(margins["ferrous"], "0.01"),
        "nonferrous_margin_mm": v.quantize(margins["nonferrous"], "0.01"),
        "stainless_margin_mm": v.quantize(margins["stainless"], "0.01"),
        "weakest_channel": weakest,
    }


@C(
    "flow_m3_per_day cod_mg_per_litre bod_mg_per_litre tss_mg_per_litre "
    "cod_limit_mg_per_litre bod_limit_mg_per_litre tss_limit_mg_per_litre"
)
def wastewater_discharge_load(values: Values) -> CalcResult:
    """Effluent pollutant loads and consent-limit exceedances.

    Concentration limits govern compliance while kilogram loads size
    the treatment plant; both are reported because dilution can pass
    a concentration limit while total load still overwhelms biology.
    Load is flow times concentration, converted to kilograms a day.
    """
    flow = values.positive("flow_m3_per_day")
    pollutants = (
        ("cod", "cod_mg_per_litre", "cod_limit_mg_per_litre"),
        ("bod", "bod_mg_per_litre", "bod_limit_mg_per_litre"),
        ("tss", "tss_mg_per_litre", "tss_limit_mg_per_litre"),
    )
    loads: dict[str, Decimal] = {}
    exceedances: list[str] = []
    for pollutant, concentration_name, limit_name in pollutants:
        concentration = values.decimal(concentration_name)
        wastewater_discharge_limit = values.positive(limit_name)
        loads[pollutant] = flow * concentration / 1000
        if concentration > wastewater_discharge_limit:
            exceedances.append(pollutant)
    return "discharge_breach" if exceedances else "discharge_compliant", {
        "flow_m3_per_day": v.quantize(flow),
        "cod_kg_per_day": v.quantize(loads["cod"], "0.0001"),
        "bod_kg_per_day": v.quantize(loads["bod"], "0.0001"),
        "tss_kg_per_day": v.quantize(loads["tss"], "0.0001"),
        "total_load_kg_per_day": v.quantize(sum(loads.values(), Decimal(0)), "0.0001"),
        "exceedances": ",".join(exceedances),
    }


@C("levels_dba:t hours:t")
def noise_exposure_dose(values: Values) -> CalcResult:
    """Shift noise dose and time-weighted average from level segments.

    Dose uses the five-decibel exchange rate: allowable hours halve
    for every five decibels above ninety. Segments at different
    machines add by dose, not by averaging decibels, which would
    understate the loudest hour's contribution.
    """
    levels = values.decimal_list("levels_dba")
    segment_hours = values.decimal_list("hours")
    segments = paired_lengths(levels, segment_hours, "levels_dba/hours")
    total_hours = sum(segment_hours, Decimal(0))
    if total_hours <= 0 or total_hours > 24:
        raise out_of_range("hours must total a positive shift up to 24")
    dose_pct = Decimal(0)
    for slot in range(segments):
        level = float(levels[slot])
        allowable_hours = 8 / (2 ** ((level - 90) / 5))
        dose_pct += segment_hours[slot] / Decimal(str(allowable_hours)) * 100
    twa_dba = 90 + 16.61 * math.log10(float(dose_pct) / 100) if dose_pct > 0 else Decimal(0)
    return "noise_over_limit" if dose_pct > 100 else "noise_within_limit", {
        "segments": segments,
        "total_hours": v.quantize(total_hours),
        "dose_pct": v.quantize(dose_pct),
        "twa_dba": v.quantize(Decimal(str(twa_dba))),
        "loudest_dba": v.quantize(max(levels)),
    }


@C("natural_wet_bulb_c globe_c dry_bulb_c metabolic_watts solar:i=0")
def heat_stress_wbgt(values: Values) -> CalcResult:
    """Wet-bulb globe temperature against a workload heat limit.

    Indoor WBGT weights natural wet bulb at seventy percent; solar
    load adds globe and dry-bulb terms. Heavier metabolic work
    lowers the tolerable WBGT, so the same hall can pass for
    inspection and fail for manual fabric handling.
    """
    wet_bulb = values.decimal("natural_wet_bulb_c")
    globe = values.decimal("globe_c")
    dry_bulb = values.decimal("dry_bulb_c")
    metabolic = values.positive("metabolic_watts")
    solar = values["solar"]
    if solar not in (0, 1):
        raise out_of_range("solar must be 0 indoors or 1 outdoors")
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
    return "heat_stress_risk" if wbgt > heat_stress_limit else "heat_within_limit", {
        "wbgt_c": v.quantize(wbgt),
        "workload": workload,
        "limit_c": v.quantize(heat_stress_limit),
        "margin_c": v.quantize(heat_stress_limit - wbgt),
    }


@C(
    "load_kg horizontal_cm vertical_cm travel_cm asymmetry_deg "
    "frequency_multiplier coupling_multiplier"
)
def ergonomic_lift_index(values: Values) -> CalcResult:
    """NIOSH lifting index from geometry and declared multipliers.

    Recommended weight limit starts at twenty-three kilograms and
    falls with horizontal reach, vertical displacement, travel
    distance and trunk twist. Frequency and coupling multipliers
    are declared inputs from the assessor's tables, never invented
    inside the calculator.
    """
    ergonomic_lift_load = values.positive("load_kg")
    horizontal = values.positive("horizontal_cm")
    vertical = values.decimal("vertical_cm")
    travel = values.positive("travel_cm")
    asymmetry = values.decimal("asymmetry_deg")
    frequency = values.positive("frequency_multiplier")
    coupling = values.positive("coupling_multiplier")
    if frequency > 1 or coupling > 1 or asymmetry > 135:
        raise out_of_range("multipliers cannot exceed one and asymmetry cannot exceed 135")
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
        raise out_of_range("lift geometry drives recommended limit to zero")
    lift_index = ergonomic_lift_load / recommended
    return "lift_unsafe" if lift_index > 1 else "lift_acceptable", {
        "horizontal_factor": v.quantize(horizontal_factor, "0.0001"),
        "vertical_factor": v.quantize(vertical_factor, "0.0001"),
        "distance_factor": v.quantize(distance_factor, "0.0001"),
        "asymmetry_factor": v.quantize(asymmetry_factor, "0.0001"),
        "recommended_limit_kg": v.quantize(recommended, "0.0001"),
        "lift_index": v.quantize(lift_index, "0.0001"),
    }


@C("occupants:i exit_widths_m:t travel_distance_m max_travel_m=45 width_mm_per_person=5")
def fire_exit_capacity(values: Values) -> CalcResult:
    """Exit width capacity and travel distance for an occupied floor.

    Required clear width scales with occupant count at a stated
    millimetres-per-person rate; a single wide exit still fails the
    resilience test if it carries most of the width, because fire
    can block one route. Travel distance is checked separately.
    """
    occupants = values.positive_int("occupants")
    exit_widths = values.decimal_list("exit_widths_m")
    if any(width <= 0 for width in exit_widths):
        raise out_of_range("exit_widths_m entries must be positive")
    travel = values.decimal("travel_distance_m")
    max_travel = values.positive("max_travel_m")
    required_width = Decimal(occupants) * values.decimal("width_mm_per_person") / 1000
    provided_width = sum(exit_widths, Decimal(0))
    widest_share = max(exit_widths) / provided_width
    capacity_ok = provided_width >= required_width
    travel_ok = travel <= max_travel
    return (
        "egress_adequate"
        if capacity_ok and travel_ok and widest_share <= Decimal("0.7")
        else "egress_inadequate"
    ), {
        "occupants": occupants,
        "exits": len(exit_widths),
        "required_width_m": v.quantize(required_width, "0.0001"),
        "provided_width_m": v.quantize(provided_width, "0.0001"),
        "width_margin_m": v.quantize(provided_width - required_width, "0.0001"),
        "widest_exit_share_pct": pct(max(exit_widths), provided_width),
        "travel_distance_m": v.quantize(travel),
    }


@C("quantities_kg:t hazard_weights:t largest_container_litres bund_capacity_litres")
def chemical_storage_risk(values: Values) -> CalcResult:
    """Hazard-weighted chemical inventory against bund containment.

    Inventory risk weights each chemical quantity by its declared
    hazard weight, while bund capacity must hold one hundred and
    ten percent of the largest container. Either failure is named:
    a small bund under a large drum fails however tidy the store.
    """
    quantities = values.decimal_list("quantities_kg")
    weights = values.decimal_list("hazard_weights")
    chemicals = paired_lengths(quantities, weights, "quantities_kg/hazard_weights")
    if any(weight <= 0 for weight in weights):
        raise out_of_range("hazard_weights entries must be positive")
    largest_container = values.positive("largest_container_litres")
    bund_capacity = values.decimal("bund_capacity_litres")
    risk_score = sum((quantities[slot] * weights[slot] for slot in range(chemicals)), Decimal(0))
    required_bund = largest_container * Decimal("1.1")
    bund_ok = bund_capacity >= required_bund
    return "storage_contained" if bund_ok else "bund_undersized", {
        "chemicals": chemicals,
        "total_quantity_kg": v.quantize(sum(quantities, Decimal(0))),
        "hazard_weighted_score": v.quantize(risk_score),
        "largest_container_litres": v.quantize(largest_container),
        "required_bund_litres": v.quantize(required_bund),
        "bund_margin_litres": v.quantize(bund_capacity - required_bund),
    }


@C("cord_length_cm age_years:i limit_cm")
def child_cord_length(values: Values) -> CalcResult:
    """Drawstring cord length against the age-band limit."""
    cord = values.decimal("cord_length_cm")
    age = values.nonnegative_int("age_years")
    limit = values.positive("limit_cm")
    return "cord_held" if cord <= limit else "cord_too_long", {
        "age_years": age,
        "margin_cm": v.quantize(limit - cord, "0.1"),
    }


@C("part_diameter_mm cylinder_diameter_mm part_length_mm")
def small_parts_assessment(values: Values) -> CalcResult:
    """Small-part diameter against the choke-test cylinder bore."""
    part = values.positive("part_diameter_mm")
    cylinder = values.positive("cylinder_diameter_mm")
    length = values.positive("part_length_mm")
    return "part_safe" if part > cylinder else "part_choke_risk", {
        "diameter_margin_mm": v.quantize(part - cylinder, "0.01"),
        "part_length_mm": v.quantize(length, "0.1"),
    }


@C("pull_force_n required_force_n hold_seconds:i")
def child_button_pull(values: Values) -> CalcResult:
    """Button attachment pull force held for the stated seconds."""
    force = values.positive("pull_force_n")
    required = values.positive("required_force_n")
    hold = values.positive_int("hold_seconds")
    return "button_held" if force >= required and hold >= 10 else "button_weak", {
        "margin_n": v.quantize(force - required, "0.1"),
        "hold_seconds": hold,
    }


@C("lead_ppm limit_ppm sample_mass_g")
def lead_content_assessment(values: Values) -> CalcResult:
    """Total lead content against the children's product limit."""
    lead = values.decimal("lead_ppm")
    limit = values.positive("limit_ppm")
    mass = values.positive("sample_mass_g")
    return "lead_held" if lead <= limit else "lead_over", {
        "margin_ppm": v.quantize(limit - lead, "0.1"),
        "lead_micrograms": v.quantize(lead * mass, "0.1"),
    }


@C("phthalate_bp:bp limit_bp:bp")
def phthalate_content(values: Values) -> CalcResult:
    """Phthalate share of plasticised material against the limit."""
    content = values.integer("phthalate_bp")
    limit = values.integer("limit_bp")
    return "phthalate_held" if content <= limit else "phthalate_over", {
        "margin_bp": limit - content,
        "content_pct": v.quantize(Decimal(content) / 100, "0.01"),
    }


@C("flame_spread_seconds:i specimen_length_cm required_seconds:i")
def child_sleepwear_flame(values: Values) -> CalcResult:
    """Flame spread time over the specimen against the sleepwear rule."""
    seconds = values.positive_int("flame_spread_seconds")
    length = values.positive("specimen_length_cm")
    required = values.positive_int("required_seconds")
    return "sleepwear_held" if seconds >= required else "sleepwear_burns_fast", {
        "spread_cm_per_second": v.quantize(length / seconds, "0.01"),
        "margin_seconds": seconds - required,
    }


@C("toggle_diameter_mm cord_diameter_mm")
def drawstring_toggle_fit(values: Values) -> CalcResult:
    """Toggle bore against cord diameter for a secure grip."""
    toggle = values.positive("toggle_diameter_mm")
    cord = values.positive("cord_diameter_mm")
    return "toggle_grips" if toggle <= cord * Decimal("1.5") else "toggle_slips", {
        "bore_ratio": v.quantize(toggle / cord, "0.001")
    }


@C("seam_force_n required_force_n stitches_per_cm")
def child_seam_strength(values: Values) -> CalcResult:
    """Seam breaking force at the stated stitch density."""
    force = values.positive("seam_force_n")
    required = values.positive("required_force_n")
    density = values.positive("stitches_per_cm")
    return "seam_held" if force >= required else "seam_weak", {
        "margin_n": v.quantize(force - required, "0.1"),
        "force_per_stitch_n": v.quantize(force / density, "0.01"),
    }


@C("particles:i limit:i particle_size_um")
def cleanroom_particle_count(values: Values) -> CalcResult:
    """Particle count at the stated size against the class limit."""
    particles = values.nonnegative_int("particles")
    limit = values.positive_int("limit")
    size = values.positive("particle_size_um")
    return "class_held" if particles <= limit else "class_breached", {
        "margin": limit - particles,
        "particle_size_um": v.quantize(size, "0.1"),
    }


@C("lint_particles:i limit:i")
def cleanroom_lint_shedding(values: Values) -> CalcResult:
    """Lint shedding count against the garment class limit."""
    lint = values.nonnegative_int("lint_particles")
    limit = values.positive_int("limit")
    return "lint_held" if lint <= limit else "lint_sheds", {
        "margin": limit - lint,
        "share_of_limit_pct": pct(Decimal(lint), Decimal(limit)),
    }


@C("wash_cycles:i rated_cycles:i")
def cleanroom_garment_life(values: Values) -> CalcResult:
    """Cleanroom garment wash cycles against rated service life."""
    cycles = values.nonnegative_int("wash_cycles")
    rated = values.positive_int("rated_cycles")
    return "garment_in_life" if cycles <= rated else "garment_expired", {
        "cycles_remaining": rated - cycles,
        "life_used_pct": pct(Decimal(cycles), Decimal(rated)),
    }


@C("sterilisation_cycles:i required_cycles:i")
def cleanroom_sterilisation(values: Values) -> CalcResult:
    """Sterilisation cycles survived against the requirement."""
    cycles = values.nonnegative_int("sterilisation_cycles")
    required = values.positive_int("required_cycles")
    return "sterile_held" if cycles >= required else "sterile_short", {"margin": cycles - required}


@C("hood_coverage_bp:bp required_bp:bp")
def cleanroom_hood_coverage(values: Values) -> CalcResult:
    """Hood and mask coverage share against the gowning requirement."""
    coverage = values.integer("hood_coverage_bp")
    required = values.integer("required_bp")
    return "coverage_held" if coverage >= required else "coverage_gap", {
        "margin_bp": coverage - required
    }


@C("seam_tape_share_bp:bp required_bp:bp")
def cleanroom_seam_sealing(values: Values) -> CalcResult:
    """Sealed seam share against the particle-barrier requirement."""
    share = values.integer("seam_tape_share_bp")
    required = values.integer("required_bp")
    return "seams_sealed" if share >= required else "seams_open", {
        "margin_bp": share - required,
        "share_pct": v.quantize(Decimal(share) / 100, "0.01"),
    }


@C("gowning_minutes:i allowed_minutes:i")
def cleanroom_gowning_time(values: Values) -> CalcResult:
    """Gowning time against the allowed entry procedure time."""
    minutes = values.positive_int("gowning_minutes")
    allowed = values.positive_int("allowed_minutes")
    return "gowning_on_time" if minutes <= allowed else "gowning_slow", {
        "margin_minutes": allowed - minutes
    }


@C("bioburden_cfu:i limit_cfu:i")
def cleanroom_bioburden(values: Values) -> CalcResult:
    """Bioburden colony count against the garment limit."""
    cfu = values.nonnegative_int("bioburden_cfu")
    limit = values.positive_int("limit_cfu")
    return "bioburden_held" if cfu <= limit else "bioburden_over", {"margin_cfu": limit - cfu}


COMPLIANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
