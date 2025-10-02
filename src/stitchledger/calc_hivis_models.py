"""High-visibility workwear arithmetic: area, tape and luminance.

Visibility classes are area and retroreflection budgets;
each calculator states its measured quantity.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("quality")


@C("garment_area_m2 fluorescent_area_m2", name="hivis-background-area")
def hivis_background_area(values: Values) -> CalcResult:
    """Fluorescent background area share of the garment surface."""
    garment = values.positive("garment_area_m2")
    fluorescent = values.positive("fluorescent_area_m2")
    share = fluorescent / garment * 100
    return "hivis_class_area" if fluorescent >= Decimal("0.8") else "hivis_below_area", {
        "background_share_pct": v.quantize(share),
        "fluorescent_area_m2": v.quantize(fluorescent, "0.001"),
    }


@C(
    "tape_bands:i torso_circumference_m sleeve_bands:i sleeve_circumference_m",
    name="hivis-tape-length",
)
def hivis_tape_length(values: Values) -> CalcResult:
    """Reflective tape metres for torso and sleeve bands."""
    bands = values.positive_int("tape_bands")
    torso = values.positive("torso_circumference_m")
    sleeves = values.positive_int("sleeve_bands")
    sleeve = values.positive("sleeve_circumference_m")
    total = bands * torso + sleeves * sleeve
    return "tape_extensive" if total > 6 else "tape_standard", {
        "tape_length_m": v.quantize(total, "0.001"),
        "torso_tape_m": v.quantize(bands * torso, "0.001"),
    }


@C("tape_length_m tape_width_mm", name="hivis-tape-area")
def hivis_tape_area(values: Values) -> CalcResult:
    """Retroreflective tape area from length and band width."""
    length = values.positive("tape_length_m")
    width = values.positive("tape_width_mm")
    area = length * width / 1000
    return "tape_area_class3" if area >= Decimal("0.2") else "tape_area_below", {
        "tape_area_m2": v.quantize(area, "0.001"),
        "tape_width_mm": v.quantize(width, "0.1"),
    }


@C("measured_luminance reference_luminance", name="hivis-luminance-factor")
def hivis_luminance_factor(values: Values) -> CalcResult:
    """Luminance factor against the reference white standard."""
    measured = values.positive("measured_luminance")
    reference = values.positive("reference_luminance")
    factor = measured / reference
    return "luminance_bright" if factor >= Decimal("0.7") else "luminance_dull", {
        "luminance_factor": v.quantize(factor, "0.001"),
        "luminance_pct": v.quantize(factor * 100),
    }


@C("intensity_cd lux illuminance_area_m2", name="hivis-retro-coefficient")
def hivis_retro_coefficient(values: Values) -> CalcResult:
    """Coefficient of retroreflection from intensity and illuminance."""
    intensity = values.positive("intensity_cd")
    lux = values.positive("lux")
    area = values.positive("illuminance_area_m2")
    coefficient = intensity / (lux * area)
    return "retro_bright" if coefficient >= 330 else "retro_dim", {
        "retro_coefficient": v.quantize(coefficient, "0.1"),
        "intensity_cd": v.quantize(intensity, "0.1"),
    }


@C("initial_coefficient washed_coefficient cycles:i", name="hivis-wash-durability")
def hivis_wash_durability(values: Values) -> CalcResult:
    """Retroreflection retained after wash cycles against initial."""
    initial = values.positive("initial_coefficient")
    washed = values.positive("washed_coefficient")
    cycles = values.positive_int("cycles")
    retained = washed / initial * 100
    per_cycle = (100 - retained) / cycles
    return "tape_durable" if retained >= 80 else "tape_fading", {
        "retained_pct": v.quantize(retained),
        "loss_per_cycle_pct": v.quantize(per_cycle, "0.001"),
    }


@C("torso_length_cm bands:i band_width_cm", name="hivis-band-spacing")
def hivis_band_spacing(values: Values) -> CalcResult:
    """Gap between reflective bands along the torso length."""
    torso = values.positive("torso_length_cm")
    bands = values.positive_int("bands")
    width = values.positive("band_width_cm")
    covered = bands * width
    gap = (torso - covered) / (bands + 1)
    return "bands_spread" if gap >= 5 else "bands_crowded", {
        "band_gap_cm": v.quantize(gap, "0.1"),
        "covered_length_cm": v.quantize(covered, "0.1"),
    }


@C("trim_area_m2 garment_area_m2", name="hivis-contrast-trim")
def hivis_contrast_trim(values: Values) -> CalcResult:
    """Contrast trim share beside fluorescent background material."""
    trim = values.positive("trim_area_m2")
    garment = values.positive("garment_area_m2")
    share = trim / garment * 100
    return "trim_prominent" if share > 20 else "trim_minor", {
        "trim_share_pct": v.quantize(share),
        "trim_area_m2": v.quantize(trim, "0.001"),
    }


@C("uv_hours fade_bp_per_100h", name="hivis-uv-exposure")
def hivis_uv_exposure(values: Values) -> CalcResult:
    """Fluorescent fade share after stated ultraviolet exposure."""
    hours = values.positive("uv_hours")
    rate = values.positive("fade_bp_per_100h")
    fade_bp = hours / 100 * rate
    return "uv_faded" if fade_bp > 1500 else "uv_stable", {
        "fade_pct": v.quantize(fade_bp / 100),
        "retained_pct": v.quantize(100 - fade_bp / 100),
    }


@C("seam_force_n tape_width_mm", name="hivis-tape-seam-strength")
def hivis_tape_seam_strength(values: Values) -> CalcResult:
    """Tape seam strength per millimetre of tape width."""
    force = values.positive("seam_force_n")
    width = values.positive("tape_width_mm")
    per_mm = force / width
    return "tape_seam_strong" if per_mm >= 3 else "tape_seam_weak", {
        "strength_n_per_mm": v.quantize(per_mm, "0.001"),
        "seam_force_n": v.quantize(force, "0.1"),
    }


@C("segment_mm gap_mm tape_length_m", name="hivis-segmented-tape")
def hivis_segmented_tape(values: Values) -> CalcResult:
    """Segmented tape reflective coverage over its length."""
    segment = values.positive("segment_mm")
    gap = values.positive("gap_mm")
    length = values.positive("tape_length_m")
    coverage = segment / (segment + gap) * 100
    reflective_m = length * coverage / 100
    return "segment_open" if coverage < 70 else "segment_dense", {
        "coverage_pct": v.quantize(coverage),
        "reflective_length_m": v.quantize(reflective_m, "0.001"),
    }


@C("exposure_seconds char_length_mm limit_mm", name="hivis-flame-tape")
def hivis_flame_tape(values: Values) -> CalcResult:
    """Flame char length margin against the stated limit."""
    seconds = values.positive("exposure_seconds")
    char = values.positive("char_length_mm")
    limit = values.positive("limit_mm")
    margin = limit - char
    rate = char / seconds
    return "flame_tape_pass" if margin >= 0 else "flame_tape_fail", {
        "char_margin_mm": v.quantize(margin, "0.1"),
        "char_rate_mm_per_s": v.quantize(rate, "0.001"),
    }


@C("dry_coefficient wet_coefficient", name="hivis-rain-visibility")
def hivis_rain_visibility(values: Values) -> CalcResult:
    """Wet retroreflection retained against dry performance."""
    dry = values.positive("dry_coefficient")
    wet = values.positive("wet_coefficient")
    retained = wet / dry * 100
    return "rain_visible" if retained >= 75 else "rain_dim", {
        "wet_retained_pct": v.quantize(retained),
        "wet_coefficient": v.quantize(wet, "0.1"),
    }


@C("background_m2 tape_m2", name="hivis-garment-class")
def hivis_garment_class(values: Values) -> CalcResult:
    """Combined visible area for garment class assessment."""
    background = values.positive("background_m2")
    tape = values.positive("tape_m2")
    combined = background + tape
    return "class_three_area" if background >= Decimal("0.8") and tape >= Decimal(
        "0.2"
    ) else "below_class_three", {
        "combined_visible_m2": v.quantize(combined, "0.001"),
        "tape_share_pct": pct(tape, combined),
    }


@C("tape_length_m tape_cents_per_m garments:i", name="hivis-tape-cost")
def hivis_tape_cost(values: Values) -> CalcResult:
    """Reflective tape cost per garment and per batch."""
    length = values.positive("tape_length_m")
    rate = values.positive("tape_cents_per_m")
    garments = values.positive_int("garments")
    each = length * rate
    batch = each * garments
    return "tape_cost_high" if each > 300 else "tape_cost_standard", {
        "tape_cents_per_garment": v.quantize(each, "1"),
        "batch_tape_cents": v.quantize(batch, "1"),
    }


@C("wear_hours_per_week inspection_hours_limit", name="hivis-inspection-interval")
def hivis_inspection_interval(values: Values) -> CalcResult:
    """Weeks between hi-vis inspections at stated wear rate."""
    wear = values.positive("wear_hours_per_week")
    limit = values.positive("inspection_hours_limit")
    weeks = limit / wear
    return "inspection_frequent" if weeks < 26 else "inspection_annual", {
        "weeks_between_inspections": v.quantize(weeks, "0.1"),
        "inspections_per_year": v.quantize(Decimal(52) / weeks),
    }


HIVIS_MODELS_CALCS: tuple[Calc, ...] = C.calcs
