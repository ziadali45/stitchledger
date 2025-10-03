"""Sublimation transfer arithmetic: paper, press and colour.

Sublimation quality is transfer yield, dwell and density;
each calculator states its process model.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("paper_area_m2 garment_area_m2", name="sublimation-transfer-yield")
def sublimation_transfer_yield(values: Values) -> CalcResult:
    """Transfer paper utilisation against garment print area."""
    paper = values.positive("paper_area_m2")
    garment = values.positive("garment_area_m2")
    yield_share = garment / paper * 100
    return "paper_efficient" if yield_share >= 80 else "paper_wasteful", {
        "paper_yield_pct": v.quantize(yield_share),
        "waste_area_m2": v.quantize(paper - garment, "0.001"),
    }


@C("press_kw press_seconds garments:i", name="sublimation-press-energy")
def sublimation_press_energy(values: Values) -> CalcResult:
    """Heat press energy per garment at stated dwell."""
    power = values.positive("press_kw")
    seconds = values.positive("press_seconds")
    garments = values.positive_int("garments")
    kwh_each = power * seconds / 3600
    batch = kwh_each * garments
    return "press_energy_high" if kwh_each > Decimal("0.03") else "press_energy_standard", {
        "kwh_per_garment": v.quantize(kwh_each, "0.001"),
        "batch_kwh": v.quantize(batch),
    }


@C("ink_g_per_m2 print_area_m2", name="sublimation-ink-load")
def sublimation_ink_load(values: Values) -> CalcResult:
    """Sublimation ink grams laid on the transfer sheet."""
    load = values.positive("ink_g_per_m2")
    area = values.positive("print_area_m2")
    grams = load * area
    return "ink_load_heavy" if load > 12 else "ink_load_light", {
        "ink_grams": v.quantize(grams, "0.001"),
        "ink_g_per_m2": v.quantize(load, "0.1"),
    }


@C("target_density achieved_density", name="sublimation-colour-shift")
def sublimation_colour_shift(values: Values) -> CalcResult:
    """Colour density achieved against the sublimation target."""
    target = values.positive("target_density")
    achieved = values.positive("achieved_density")
    share = achieved / target * 100
    return "colour_on_target" if share >= 95 else "colour_pale", {
        "density_share_pct": v.quantize(share),
        "density_gap": v.quantize(achieved - target, "0.001"),
    }


@C("polyester_bp:bp minimum_bp:bp", name="sublimation-polyester-share")
def sublimation_polyester_share(values: Values) -> CalcResult:
    """Polyester content margin over the sublimation minimum."""
    polyester = values.bp_frac("polyester_bp")
    minimum = values.bp_frac("minimum_bp")
    margin = (polyester - minimum) * 100
    return "polyester_suitable" if margin >= 0 else "polyester_risky", {
        "polyester_margin_points": v.quantize(margin),
        "polyester_pct": v.quantize(polyester * 100),
    }


@C("paper_shift_mm print_width_cm", name="sublimation-ghosting-risk")
def sublimation_ghosting_risk(values: Values) -> CalcResult:
    """Paper shift share of print width for ghosting risk."""
    shift = values.positive("paper_shift_mm")
    width = values.positive("print_width_cm")
    share = shift / (width * 10) * 100
    return "ghosting_likely" if shift > 1 else "ghosting_unlikely", {
        "shift_share_pct": v.quantize(share, "0.001"),
        "shift_mm": v.quantize(shift, "0.1"),
    }


@C("force_n platen_area_m2", name="sublimation-press-pressure")
def sublimation_press_pressure(values: Values) -> CalcResult:
    """Press pressure from force over platen area."""
    force = values.positive("force_n")
    area = values.positive("platen_area_m2")
    kpa = force / area / 1000
    return "pressure_firm" if kpa > 35 else "pressure_light", {
        "pressure_kpa": v.quantize(kpa, "0.1"),
        "force_n": v.quantize(force, "0.1"),
    }


@C("dwell_seconds fabric_thickness_mm", name="sublimation-dwell-window")
def sublimation_dwell_window(values: Values) -> CalcResult:
    """Dwell seconds per millimetre of fabric thickness."""
    dwell = values.positive("dwell_seconds")
    thickness = values.positive("fabric_thickness_mm")
    per_mm = dwell / thickness
    return "dwell_long" if per_mm > 60 else "dwell_short", {
        "seconds_per_mm": v.quantize(per_mm, "0.1"),
        "dwell_seconds": v.quantize(dwell, "0.1"),
    }


@C("paper_cents_per_m2 area_m2 garments:i", name="sublimation-paper-cost")
def sublimation_paper_cost(values: Values) -> CalcResult:
    """Transfer paper cost per garment and batch."""
    rate = values.positive("paper_cents_per_m2")
    area = values.positive("area_m2")
    garments = values.positive_int("garments")
    each = rate * area
    batch = each * garments
    return "paper_cost_high" if each > 120 else "paper_cost_standard", {
        "paper_cents_per_garment": v.quantize(each, "1"),
        "batch_paper_cents": v.quantize(batch, "1"),
    }


@C("before_cm after_cm", name="sublimation-shrink-press")
def sublimation_shrink_press(values: Values) -> CalcResult:
    """Fabric shrinkage share through the sublimation press."""
    before = values.positive("before_cm")
    after = values.positive("after_cm")
    shrink = (before - after) / before * 100
    return "press_shrink_high" if shrink > 3 else "press_shrink_low", {
        "press_shrink_pct": v.quantize(shrink),
        "length_lost_cm": v.quantize(before - after, "0.1"),
    }


@C("offset_mm tolerance_mm", name="sublimation-registration")
def sublimation_registration(values: Values) -> CalcResult:
    """Registration offset margin against stated tolerance."""
    offset = values.positive("offset_mm")
    tolerance = values.positive("tolerance_mm")
    margin = tolerance - offset
    share = offset / tolerance * 100
    return "registration_fail" if margin < 0 else "registration_pass", {
        "offset_margin_mm": v.quantize(margin, "0.001"),
        "tolerance_used_pct": v.quantize(share),
    }


@C("presses:i cycle_seconds shift_hours", name="sublimation-batch-rate")
def sublimation_batch_rate(values: Values) -> CalcResult:
    """Sublimation output per shift across heat presses."""
    presses = values.positive_int("presses")
    cycle = values.positive("cycle_seconds")
    shift = values.positive("shift_hours")
    per_press = shift * 3600 / cycle
    total = per_press * presses
    return "sublimation_capacity_high" if total > 1500 else "sublimation_capacity_low", {
        "garments_per_shift": v.quantize(total, "1"),
        "garments_per_press": v.quantize(per_press, "1"),
    }


@C("penetration_um fibre_diameter_um", name="sublimation-ink-penetration")
def sublimation_ink_penetration(values: Values) -> CalcResult:
    """Ink penetration depth against fibre diameter."""
    penetration = values.positive("penetration_um")
    fibre = values.positive("fibre_diameter_um")
    ratio = penetration / fibre
    return "penetration_deep" if ratio > 2 else "penetration_surface", {
        "penetration_ratio": v.quantize(ratio, "0.001"),
        "penetration_um": v.quantize(penetration, "0.1"),
    }


@C("initial_density washed_density", name="sublimation-wash-retention")
def sublimation_wash_retention(values: Values) -> CalcResult:
    """Sublimation density retained after washing."""
    initial = values.positive("initial_density")
    washed = values.positive("washed_density")
    retained = washed / initial * 100
    return "sublimation_fast" if retained >= 92 else "sublimation_fading", {
        "retained_density_pct": v.quantize(retained),
        "density_loss": v.quantize(initial - washed, "0.001"),
    }


@C("bleed_mm line_width_mm", name="sublimation-edge-bleed")
def sublimation_edge_bleed(values: Values) -> CalcResult:
    """Edge bleed share of printed line width."""
    bleed = values.positive("bleed_mm")
    line = values.positive("line_width_mm")
    share = bleed / line * 100
    return "bleed_visible" if share > 15 else "bleed_sharp", {
        "bleed_share_pct": v.quantize(share),
        "bleed_mm": v.quantize(bleed, "0.001"),
    }


@C("press_temp_c scorch_temp_c", name="sublimation-temperature-margin")
def sublimation_temperature_margin(values: Values) -> CalcResult:
    """Press temperature margin below fabric scorch point."""
    press = values.positive("press_temp_c")
    scorch = values.positive("scorch_temp_c")
    margin = scorch - press
    return "scorch_risk" if margin < 15 else "scorch_safe", {
        "temperature_margin_c": v.quantize(margin, "0.1"),
        "press_temp_c": v.quantize(press, "0.1"),
    }


SUBLIMATION_MODELS_CALCS: tuple[Calc, ...] = C.calcs
