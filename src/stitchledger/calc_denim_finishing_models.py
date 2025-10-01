"""Denim finishing arithmetic: stone, enzyme, ozone, laser and spray.

Dry and wet denim processes state their dose, exposure and
load models so wash recipes compare on numbers, not habit.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("stone_kg garment_kg", name="denim-stone-ratio")
def denim_stone_ratio(values: Values) -> CalcResult:
    """Stone load against garment weight for abrasion balance."""
    stone = values.positive("stone_kg")
    garments = values.positive("garment_kg")
    ratio = stone / garments
    return "stone_heavy" if ratio > 1 else "stone_balanced", {
        "stone_ratio": v.quantize(ratio, "0.001"),
        "stone_per_garment_kg": v.quantize(stone / garments, "0.001"),
    }


@C("dose_g_per_litre bath_litres garment_kg", name="denim-cellulase-dose")
def denim_cellulase_dose(values: Values) -> CalcResult:
    """Cellulase dose stated per garment kilogram at bath volume."""
    dose = values.positive("dose_g_per_litre")
    bath = values.positive("bath_litres")
    garments = values.positive("garment_kg")
    total_g = dose * bath
    per_kg = total_g / garments
    return "enzyme_strong" if per_kg > 15 else "enzyme_standard", {
        "enzyme_total_g": v.quantize(total_g),
        "enzyme_g_per_kg": v.quantize(per_kg),
    }


@C("ozone_minutes fade_per_minute_bp target_fade_bp:bp", name="denim-ozone-fade")
def denim_ozone_fade(values: Values) -> CalcResult:
    """Ozone exposure minutes to reach a stated fade target."""
    minutes = values.positive("ozone_minutes")
    rate = values.positive("fade_per_minute_bp")
    target = values.bp_frac("target_fade_bp")
    achieved_bp = minutes * rate
    needed = target * 10000 / rate
    return "ozone_reached" if achieved_bp >= target * 10000 else "ozone_short", {
        "achieved_fade_bp": v.quantize(achieved_bp, "1"),
        "minutes_needed": v.quantize(needed, "0.1"),
    }


@C("whisker_mm thigh_width_cm", name="denim-whisker-depth")
def denim_whisker_depth(values: Values) -> CalcResult:
    """Whisker crease depth against thigh width for hand-sanding guides."""
    whisker = values.positive("whisker_mm")
    thigh = values.positive("thigh_width_cm")
    share = whisker / (thigh * 10) * 100
    return "whisker_deep" if share > 5 else "whisker_soft", {
        "whisker_share_pct": v.quantize(share),
        "whisker_mm": v.quantize(whisker, "0.1"),
    }


@C("power_w speed_mm_per_second passes:i", name="denim-laser-power")
def denim_laser_power(values: Values) -> CalcResult:
    """Laser energy per millimetre across stated passes."""
    power = values.positive("power_w")
    speed = values.positive("speed_mm_per_second")
    passes = values.positive_int("passes")
    per_pass = power / speed
    total = per_pass * passes
    return "laser_burn_risk" if total > 2 else "laser_safe", {
        "energy_j_per_mm": v.quantize(total, "0.001"),
        "energy_per_pass": v.quantize(per_pass, "0.001"),
    }


@C("solution_ml garments:i concentration_bp:bp", name="denim-spray-pp-dose")
def denim_spray_pp_dose(values: Values) -> CalcResult:
    """Potassium permanganate spray volume and active dose per garment."""
    solution = values.positive("solution_ml")
    garments = values.positive_int("garments")
    strength = values.bp_frac("concentration_bp")
    per_garment = solution / garments
    active = per_garment * strength
    return "pp_strong" if active > 2 else "pp_standard", {
        "solution_ml_per_garment": v.quantize(per_garment, "0.1"),
        "active_ml_per_garment": v.quantize(active, "0.001"),
    }


@C("coating_gsm fabric_gsm add_on_bp:bp", name="denim-back-coating")
def denim_back_coating(values: Values) -> CalcResult:
    """Resin back-coating add-on weight against base denim weight."""
    coating = values.positive("coating_gsm")
    fabric = values.positive("fabric_gsm")
    add_on = values.bp_frac("add_on_bp")
    added = fabric * add_on
    total = fabric + added
    return "coating_heavy" if added > coating else "coating_light", {
        "added_gsm": v.quantize(added, "0.1"),
        "total_gsm": v.quantize(total, "0.1"),
    }


@C("rinse_litres garment_kg rinses:i", name="denim-rinse-water")
def denim_rinse_water(values: Values) -> CalcResult:
    """Rinse water per garment kilogram across the rinse sequence."""
    litres = values.positive("rinse_litres")
    garments = values.positive("garment_kg")
    rinses = values.positive_int("rinses")
    total = litres * rinses
    per_kg = total / garments
    return "rinse_thirsty" if per_kg > 30 else "rinse_lean", {
        "total_rinse_litres": v.quantize(total),
        "litres_per_kg": v.quantize(per_kg),
    }


@C("dye_g fabric_kg exhaustion_bp:bp", name="denim-tint-uptake")
def denim_tint_uptake(values: Values) -> CalcResult:
    """Tint dye exhausted onto fabric against dosed amount."""
    dye = values.positive("dye_g")
    fabric = values.positive("fabric_kg")
    exhaustion = values.bp_frac("exhaustion_bp")
    on_fabric = dye * exhaustion
    per_kg = on_fabric / fabric
    return "tint_deep" if per_kg > 5 else "tint_pale", {
        "dye_on_fabric_g": v.quantize(on_fabric),
        "dye_g_per_kg": v.quantize(per_kg),
    }


@C("initial_gsm final_gsm", name="denim-abrasion-loss")
def denim_abrasion_loss(values: Values) -> CalcResult:
    """Mass loss share after stone abrasion against starting weight."""
    initial = values.positive("initial_gsm")
    final = values.positive("final_gsm")
    loss = initial - final
    share = loss / initial * 100
    return "abrasion_severe" if share > 8 else "abrasion_mild", {
        "mass_loss_gsm": v.quantize(loss, "0.1"),
        "mass_loss_pct": v.quantize(share),
    }


@C("pressed_angle_deg recovered_angle_deg", name="denim-crease-retention")
def denim_crease_retention(values: Values) -> CalcResult:
    """Crease angle retained after recovery against pressed angle."""
    pressed = values.positive("pressed_angle_deg")
    recovered = values.positive("recovered_angle_deg")
    retained = recovered / pressed * 100
    return "crease_held" if retained >= 80 else "crease_relaxed", {
        "retention_pct": v.quantize(retained),
        "angle_lost_deg": v.quantize(recovered - pressed, "0.1"),
    }


@C("target_length_cm shrinkage_bp:bp", name="denim-shrink-compensation")
def denim_shrink_compensation(values: Values) -> CalcResult:
    """Cut length allowance so washed length lands on target."""
    target = values.positive("target_length_cm")
    shrinkage = values.bp_frac("shrinkage_bp")
    cut = target / (1 - shrinkage)
    allowance = cut - target
    return "shrinkage_high" if shrinkage > Decimal("0.08") else "shrinkage_standard", {
        "cut_length_cm": v.quantize(cut, "0.1"),
        "allowance_cm": v.quantize(allowance, "0.1"),
    }


@C("twist_cm inseam_cm", name="denim-hem-twist")
def denim_hem_twist(values: Values) -> CalcResult:
    """Leg twist share of inseam after wash for skew control."""
    twist = values.decimal("twist_cm")
    inseam = values.positive("inseam_cm")
    share = abs(twist) / inseam * 100
    return "twist_reject" if share > 3 else "twist_accepted", {
        "twist_share_pct": v.quantize(share),
        "twist_cm": v.quantize(twist, "0.1"),
    }


@C("stain_area_cm2 pocket_area_cm2", name="denim-pocket-stain")
def denim_pocket_stain(values: Values) -> CalcResult:
    """Pocket staining coverage after spray and neutralising."""
    stain = values.positive("stain_area_cm2")
    pocket = values.positive("pocket_area_cm2")
    coverage = stain / pocket * 100
    return "stain_visible" if coverage > 10 else "stain_clean", {
        "stain_coverage_pct": v.quantize(coverage),
        "clean_area_cm2": v.quantize(pocket - stain, "0.1"),
    }


@C("wet_kg dryer_capacity_kg cycle_minutes", name="denim-dryer-load")
def denim_dryer_load(values: Values) -> CalcResult:
    """Dryer load share and garments dried per hour at cycle time."""
    wet = values.positive("wet_kg")
    capacity = values.positive("dryer_capacity_kg")
    cycle = values.positive("cycle_minutes")
    load_share = wet / capacity * 100
    per_hour = wet * 60 / cycle
    return "dryer_overloaded" if load_share > 90 else "dryer_balanced", {
        "load_share_pct": v.quantize(load_share),
        "kg_per_hour": v.quantize(per_hour, "0.1"),
    }


@C("garments:i scrape_minutes_per_garment operators:i", name="denim-manual-scrape-rate")
def denim_manual_scrape_rate(values: Values) -> CalcResult:
    """Manual scraping throughput per operator shift hour."""
    garments = values.positive_int("garments")
    minutes = values.positive("scrape_minutes_per_garment")
    operators = values.positive_int("operators")
    total_minutes = garments * minutes
    per_operator_hour = Decimal(60) / minutes
    return "scrape_bottleneck" if total_minutes > operators * 480 else "scrape_flowing", {
        "total_scrape_minutes": v.quantize(total_minutes),
        "garments_per_operator_hour": v.quantize(per_operator_hour),
    }


DENIM_FINISHING_MODELS_CALCS: tuple[Calc, ...] = C.calcs
