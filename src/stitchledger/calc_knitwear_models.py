"""Flatbed knitwear arithmetic: gauge, loop, density and linking.

Knitted panels are counted in courses and wales before they
are weighed; each calculator states its counting model.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("gauge_per_inch bed_width_inch", name="knit-gauge-needles")
def knit_gauge_needles(values: Values) -> CalcResult:
    """Working needles across a flatbed machine bed width."""
    gauge = values.positive("gauge_per_inch")
    width = values.positive("bed_width_inch")
    needles = gauge * width
    return "knit_fine_gauge" if gauge >= 12 else "knit_coarse_gauge", {
        "needle_count": v.quantize(needles, "1"),
        "pitch_mm": v.quantize(Decimal("25.4") / gauge, "0.001"),
    }


@C("yarn_m courses:i wales:i", name="knit-loop-length")
def knit_loop_length(values: Values) -> CalcResult:
    """Loop length from yarn consumed over stated courses and wales."""
    yarn = values.positive("yarn_m")
    courses = values.positive_int("courses")
    wales = values.positive_int("wales")
    loops = courses * wales
    loop_mm = yarn * 1000 / loops
    return "loop_long" if loop_mm > 6 else "loop_tight", {
        "loop_length_mm": v.quantize(loop_mm, "0.001"),
        "total_loops": loops,
    }


@C("courses:i length_cm", name="knit-course-density")
def knit_course_density(values: Values) -> CalcResult:
    """Courses per centimetre and row height from knitted length."""
    courses = values.positive_int("courses")
    length = values.positive("length_cm")
    per_cm = courses / length
    row_mm = length * 10 / courses
    return "knit_dense_rows" if per_cm > 8 else "knit_open_rows", {
        "courses_per_cm": v.quantize(per_cm),
        "row_height_mm": v.quantize(row_mm, "0.001"),
    }


@C("wales:i width_cm", name="knit-wale-density")
def knit_wale_density(values: Values) -> CalcResult:
    """Wales per centimetre and wale spacing from panel width."""
    wales = values.positive_int("wales")
    width = values.positive("width_cm")
    per_cm = wales / width
    spacing = width * 10 / wales
    return "knit_dense_wales" if per_cm > 7 else "knit_open_wales", {
        "wales_per_cm": v.quantize(per_cm),
        "wale_spacing_mm": v.quantize(spacing, "0.001"),
    }


@C("panel_area_m2 fabric_gsm panels:i", name="knit-panel-set-weight")
def knit_panel_set_weight(values: Values) -> CalcResult:
    """Panel weight across a garment set at stated fabric weight."""
    area = values.positive("panel_area_m2")
    gsm = values.positive("fabric_gsm")
    panels = values.positive_int("panels")
    each_g = area * gsm
    total_g = each_g * panels
    return "knit_heavy_panel" if each_g > 250 else "knit_light_panel", {
        "panel_weight_g": v.quantize(each_g, "0.1"),
        "set_weight_g": v.quantize(total_g, "0.1"),
    }


@C("garments:i yarn_g_per_garment waste_bp:bp", name="knit-yarn-order")
def knit_yarn_order(values: Values) -> CalcResult:
    """Yarn to order including knitting waste allowance."""
    garments = values.positive_int("garments")
    per_garment = values.positive("yarn_g_per_garment")
    waste = values.bp_frac("waste_bp")
    net_kg = garments * per_garment / 1000
    gross_kg = net_kg * (1 + waste)
    return "yarn_order_large" if gross_kg > 500 else "yarn_order_standard", {
        "net_yarn_kg": v.quantize(net_kg),
        "gross_yarn_kg": v.quantize(gross_kg),
    }


@C("courses:i courses_per_minute garments:i", name="knit-machine-hours")
def knit_machine_hours(values: Values) -> CalcResult:
    """Machine hours for a garment batch at carriage speed."""
    courses = values.positive_int("courses")
    speed = values.positive("courses_per_minute")
    garments = values.positive_int("garments")
    minutes_each = courses / speed
    hours = minutes_each * garments / 60
    return "knit_capacity_tight" if hours > 160 else "knit_capacity_open", {
        "minutes_per_garment": v.quantize(minutes_each, "0.1"),
        "machine_hours": v.quantize(hours),
    }


@C("stretched_cm recovered_cm original_cm", name="knit-rib-recovery-share")
def knit_rib_recovery_share(values: Values) -> CalcResult:
    """Rib recovery share after stretch against original width."""
    stretched = values.positive("stretched_cm")
    recovered = values.positive("recovered_cm")
    original = values.positive("original_cm")
    growth = recovered - original
    recovery = (stretched - recovered) / (stretched - original) * 100
    return "rib_recovered" if recovery >= 85 else "rib_bagged", {
        "recovery_pct": v.quantize(recovery),
        "growth_cm": v.quantize(growth, "0.1"),
    }


@C("colour_blocks:i ends_per_block:i garments:i", name="knit-intarsia-ends")
def knit_intarsia_ends(values: Values) -> CalcResult:
    """Intarsia yarn ends to secure across a garment batch."""
    blocks = values.positive_int("colour_blocks")
    ends = values.positive_int("ends_per_block")
    garments = values.positive_int("garments")
    per_garment = blocks * ends
    total = per_garment * garments
    return "intarsia_complex" if per_garment > 40 else "intarsia_simple", {
        "ends_per_garment": per_garment,
        "total_ends": total,
    }


@C("float_wales:i wale_spacing_mm", name="knit-jacquard-float")
def knit_jacquard_float(values: Values) -> CalcResult:
    """Jacquard float length from wale count and spacing."""
    wales = values.positive_int("float_wales")
    spacing = values.positive("wale_spacing_mm")
    float_mm = wales * spacing
    return "float_snag_risk" if float_mm > 12 else "float_safe", {
        "float_length_mm": v.quantize(float_mm, "0.1"),
        "float_wales": wales,
    }


@C("cross_wales:i cable_width_cm", name="knit-cable-cross")
def knit_cable_cross(values: Values) -> CalcResult:
    """Cable cross density against cable width for relief depth."""
    wales = values.positive_int("cross_wales")
    width = values.positive("cable_width_cm")
    per_cm = wales / width
    return "cable_raised" if per_cm > 3 else "cable_flat", {
        "cross_wales_per_cm": v.quantize(per_cm),
        "cable_width_cm": v.quantize(width, "0.1"),
    }


@C("knitted_length_cm relaxed_length_cm", name="knit-shrink-relax")
def knit_shrink_relax(values: Values) -> CalcResult:
    """Relaxation shrinkage share from machine to relaxed length."""
    knitted = values.positive("knitted_length_cm")
    relaxed = values.positive("relaxed_length_cm")
    change = relaxed - knitted
    share = change / knitted * 100
    return "relax_shrinks" if share < -5 else "relax_stable", {
        "length_change_cm": v.quantize(change, "0.1"),
        "relaxation_pct": v.quantize(share),
    }


@C("links:i minutes_per_link operators:i", name="knit-linking-rate")
def knit_linking_rate(values: Values) -> CalcResult:
    """Linking minutes and operator hours to close garment seams."""
    links = values.positive_int("links")
    minutes = values.positive("minutes_per_link")
    operators = values.positive_int("operators")
    total = links * minutes
    hours = total / 60 / operators
    return "linking_bottleneck" if hours > 8 else "linking_flowing", {
        "total_linking_minutes": v.quantize(total),
        "hours_per_operator": v.quantize(hours),
    }


@C("steam_seconds garment_kg steam_kg_per_hour", name="knit-steam-set")
def knit_steam_set(values: Values) -> CalcResult:
    """Steam consumed per garment at stated boiler rate."""
    seconds = values.positive("steam_seconds")
    garment = values.positive("garment_kg")
    rate = values.positive("steam_kg_per_hour")
    steam_kg = rate * seconds / 3600
    per_kg = steam_kg / garment
    return "steam_heavy" if per_kg > Decimal("0.5") else "steam_lean", {
        "steam_per_garment_kg": v.quantize(steam_kg, "0.001"),
        "steam_per_kg": v.quantize(per_kg, "0.001"),
    }


@C("pills:i area_cm2 grade_limit_per_cm2", name="knit-pilling-grade")
def knit_pilling_grade(values: Values) -> CalcResult:
    """Pill density against a stated grade limit per area."""
    pills = values.nonnegative_int("pills")
    area = values.positive("area_cm2")
    limit = values.positive("grade_limit_per_cm2")
    density = pills / area
    return "pilling_fail" if density > limit else "pilling_pass", {
        "pills_per_cm2": v.quantize(density, "0.001"),
        "pill_count": pills,
    }


@C("broken_needles:i courses:i needles:i", name="knit-needle-breakage")
def knit_needle_breakage(values: Values) -> CalcResult:
    """Needle breakage rate per thousand courses on the bed."""
    broken = values.nonnegative_int("broken_needles")
    courses = values.positive_int("courses")
    needles = values.positive_int("needles")
    rate = Decimal(broken * 1000) / courses
    share = Decimal(broken) / needles * 100
    return "needle_wear_high" if rate > 2 else "needle_wear_normal", {
        "breaks_per_1000_courses": v.quantize(rate, "0.001"),
        "bed_share_pct": v.quantize(share),
    }


KNITWEAR_MODELS_CALCS: tuple[Calc, ...] = C.calcs
