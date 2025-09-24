"""Maternity and adaptive pattern arithmetic split from pattern models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("bump_circumference_cm waistband_cm stretch_bp:bp")
def maternity_waistband_stretch(values: Values) -> CalcResult:
    """Waistband stretch capacity against bump circumference."""
    bump = values.positive("bump_circumference_cm")
    band = values.positive("waistband_cm")
    stretch = values.integer("stretch_bp")
    capacity = band * (1 + Decimal(stretch) / 10000)
    return "waistband_accommodates" if capacity >= bump else "waistband_tight", {
        "capacity_cm": v.quantize(capacity, "0.1"),
        "margin_cm": v.quantize(capacity - bump, "0.1"),
    }


@C("panel_length_cm growth_allowance_cm")
def maternity_panel_growth(values: Values) -> CalcResult:
    """Front panel length with growth allowance over the term."""
    panel = values.positive("panel_length_cm")
    growth = values.decimal("growth_allowance_cm")
    return "growth_covered" if growth >= 10 else "growth_short", {
        "extended_length_cm": v.quantize(panel + growth, "0.1"),
        "growth_share_pct": pct(growth, panel),
    }


@C("opening_cm required_opening_cm")
def nursing_access_opening(values: Values) -> CalcResult:
    """Nursing access opening against the functional requirement."""
    opening = values.decimal("opening_cm")
    required = values.positive("required_opening_cm")
    return "access_held" if opening >= required else "access_tight", {
        "margin_cm": v.quantize(opening - required, "0.1")
    }


@C("support_band_cm bust_cm")
def maternity_support_band(values: Values) -> CalcResult:
    """Under-bust support band width relative to bust measurement."""
    band = values.positive("support_band_cm")
    bust = values.positive("bust_cm")
    return "support_wide" if band >= 5 else "support_narrow", {"band_share_pct": pct(band, bust)}


@C("magnet_count:i closure_force_n required_force_n")
def adaptive_magnetic_closure(values: Values) -> CalcResult:
    """Magnetic closure holding force against the security requirement."""
    magnets = values.positive_int("magnet_count")
    force = values.positive("closure_force_n")
    required = values.positive("required_force_n")
    total = force * magnets
    return "closure_secure" if total >= required else "closure_weak", {
        "total_force_n": v.quantize(total, "0.1"),
        "margin_n": v.quantize(total - required, "0.1"),
    }


@C("seated_waist_cm standing_waist_cm")
def adaptive_seated_fit(values: Values) -> CalcResult:
    """Seated waist expansion the pattern must accommodate."""
    seated = values.positive("seated_waist_cm")
    standing = values.positive("standing_waist_cm")
    return "seated_ease_needed" if seated > standing + 2 else "seated_ease_standard", {
        "expansion_cm": v.quantize(seated - standing, "0.1"),
        "expansion_pct": pct(seated - standing, standing),
    }


@C("back_opening_cm garment_length_cm")
def adaptive_back_opening(values: Values) -> CalcResult:
    """Back opening share of garment length for assisted dressing."""
    opening = values.decimal("back_opening_cm")
    length = values.positive("garment_length_cm")
    share = pct(opening, length)
    return "opening_full" if share >= 60 else "opening_partial", {"opening_share_pct": share}


@C("label_height_mm required_height_mm")
def tactile_label_size(values: Values) -> CalcResult:
    """Tactile label height against the legibility requirement."""
    height = values.positive("label_height_mm")
    required = values.positive("required_height_mm")
    return "label_legible" if height >= required else "label_small", {
        "margin_mm": v.quantize(height - required, "0.01")
    }


@C("base_bust_cm grade_step_cm sizes:i")
def plus_size_bust_grading(values: Values) -> CalcResult:
    """Bust measurement range across the plus-size grade."""
    base = values.positive("base_bust_cm")
    step = values.positive("grade_step_cm")
    sizes = values.positive_int("sizes")
    largest = base + step * (sizes - 1)
    return "grade_wide" if largest - base >= 30 else "grade_standard", {
        "largest_bust_cm": v.quantize(largest, "0.1"),
        "range_cm": v.quantize(largest - base, "0.1"),
    }


@C("armhole_depth_cm bust_cm")
def plus_size_armhole(values: Values) -> CalcResult:
    """Armhole depth proportion of bust for plus sizes."""
    armhole = values.positive("armhole_depth_cm")
    bust = values.positive("bust_cm")
    return "armhole_deep" if armhole >= bust / 4 else "armhole_standard", {
        "armhole_share_pct": pct(armhole, bust)
    }


@C("dart_intake_cm waist_hip_difference_cm")
def plus_size_dart_distribution(values: Values) -> CalcResult:
    """Dart intake share of the waist-to-hip difference."""
    dart = values.decimal("dart_intake_cm")
    difference = values.positive("waist_hip_difference_cm")
    share = pct(dart, difference)
    return "dart_heavy" if share > 60 else "dart_balanced", {
        "dart_share_pct": share,
        "remaining_ease_cm": v.quantize(difference - dart, "0.1"),
    }


@C("rise_cm inseam_cm")
def plus_size_rise_proportion(values: Values) -> CalcResult:
    """Front rise proportion of inseam for seated comfort."""
    rise = values.positive("rise_cm")
    inseam = values.positive("inseam_cm")
    return "rise_high" if rise >= inseam / 3 else "rise_standard", {
        "rise_share_pct": pct(rise, inseam)
    }


@C("neck_width_cm shoulder_cm")
def plus_size_neckline(values: Values) -> CalcResult:
    """Neck width proportion of shoulder for plus-size grading."""
    neck = values.positive("neck_width_cm")
    shoulder = values.positive("shoulder_cm")
    return "neck_wide" if neck > shoulder / 3 else "neck_standard", {
        "neck_share_pct": pct(neck, shoulder)
    }


@C("sleeve_bicep_cm arm_circumference_cm ease_cm")
def plus_size_sleeve_ease(values: Values) -> CalcResult:
    """Sleeve bicep ease over arm circumference."""
    sleeve = values.positive("sleeve_bicep_cm")
    arm = values.positive("arm_circumference_cm")
    ease = values.decimal("ease_cm")
    actual = sleeve - arm
    return "sleeve_ease_held" if actual >= ease else "sleeve_tight", {
        "actual_ease_cm": v.quantize(actual, "0.1"),
        "margin_cm": v.quantize(actual - ease, "0.1"),
    }


@C("hem_sweep_cm hip_cm")
def plus_size_hem_sweep(values: Values) -> CalcResult:
    """Hem sweep flare beyond hip circumference."""
    hem = values.positive("hem_sweep_cm")
    hip = values.positive("hip_cm")
    return "hem_flared" if hem > hip else "hem_straight", {
        "flare_cm": v.quantize(hem - hip, "0.1"),
        "flare_pct": pct(hem - hip, hip),
    }


@C("fabric_width_cm panel_width_cm panels:i")
def plus_size_panel_layout(values: Values) -> CalcResult:
    """Pattern panels across fabric width for plus-size cutting."""
    fabric = values.positive("fabric_width_cm")
    panel = values.positive("panel_width_cm")
    panels = values.positive_int("panels")
    used = panel * panels
    return "layout_fits" if used <= fabric else "layout_overflows", {
        "used_cm": v.quantize(used, "0.1"),
        "waste_cm": v.quantize(fabric - used, "0.1"),
    }


MATERNITY_PATTERN_CALCS: tuple[Calc, ...] = C.calcs
