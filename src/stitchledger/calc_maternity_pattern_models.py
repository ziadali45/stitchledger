"""Maternity and adaptive pattern arithmetic split from pattern models."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
    "tactile-label-size|label_height_mm required_height_mm|"
    "a:positive:label_height_mm,b:positive:required_height_mm|-|"
    "label_legible label_small a>=b|margin_mm=v.quantize(a - b, '0.01')|"
    "Tactile label height against the legibility requirement.",
    "nursing-access-opening|opening_cm required_opening_cm|"
    "a:decimal:opening_cm,b:positive:required_opening_cm|-|access_held access_tight a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|"
    "Nursing access opening against the functional requirement.",
    "maternity-support-band|support_band_cm bust_cm|"
    "a:positive:support_band_cm,b:positive:bust_cm|-|support_wide support_narrow a>=5|"
    "band_share_pct=pct(a, b)|Under-bust support band width relative to bust measurement.",
    "plus-size-armhole|armhole_depth_cm bust_cm|"
    "a:positive:armhole_depth_cm,b:positive:bust_cm|-|armhole_deep armhole_standard a>=b/4|"
    "armhole_share_pct=pct(a, b)|Armhole depth proportion of bust for plus sizes.",
    "plus-size-rise-proportion|rise_cm inseam_cm|a:positive:rise_cm,b:positive:inseam_cm|-|"
    "rise_high rise_standard a>=b/3|rise_share_pct=pct(a, b)|"
    "Front rise proportion of inseam for seated comfort.",
    "plus-size-neckline|neck_width_cm shoulder_cm|"
    "a:positive:neck_width_cm,b:positive:shoulder_cm|-|neck_wide neck_standard a>b/3|"
    "neck_share_pct=pct(a, b)|Neck width proportion of shoulder for plus-size grading.",
    "maternity-waistband-stretch|bump_circumference_cm waistband_cm stretch_bp:bp|"
    "bump:positive:bump_circumference_cm,band:positive:waistband_cm,stretch:integer:stretch_bp|"
    "capacity=band * (1 + Decimal(stretch) / 10000)|waistband_accommodates waistband_tight "
    "capacity >= bump|capacity_cm=v.quantize(capacity, '0.1');margin_cm=v.quantize(capacity - "
    "bump, '0.1')|Waistband stretch capacity against bump circumference..",
    "maternity-panel-growth|panel_length_cm growth_allowance_cm|panel:positive:panel_length_cm,"
    "growth:decimal:growth_allowance_cm|-|growth_covered growth_short growth >= 10|"
    "extended_length_cm=v.quantize(panel + growth, '0.1');growth_share_pct=pct(growth, panel)|"
    "Front panel length with growth allowance over the term..",
    "adaptive-magnetic-closure|magnet_count:i closure_force_n required_force_n|"
    "magnets:positive_int:magnet_count,force:positive:closure_force_n,"
    "required:positive:required_force_n|total=force * magnets|closure_secure closure_weak "
    "total >= required|total_force_n=v.quantize(total, '0.1');margin_n=v.quantize(total - "
    "required, '0.1')|Magnetic closure holding force against the security requirement..",
    "adaptive-seated-fit|seated_waist_cm standing_waist_cm|seated:positive:seated_waist_cm,"
    "standing:positive:standing_waist_cm|-|seated_ease_needed seated_ease_standard seated > "
    "standing + 2|expansion_cm=v.quantize(seated - standing, '0.1');expansion_pct=pct(seated - "
    "standing, standing)|Seated waist expansion the pattern must accommodate..",
    "adaptive-back-opening|back_opening_cm garment_length_cm|opening:decimal:back_opening_cm,"
    "length:positive:garment_length_cm|share=pct(opening, length)|opening_full opening_partial "
    "share >= 60|opening_share_pct=share|Back opening share of garment length for assisted "
    "dressing..",
    "plus-size-bust-grading|base_bust_cm grade_step_cm sizes:i|base:positive:base_bust_cm,"
    "step:positive:grade_step_cm,sizes:positive_int:sizes|largest=base + step * (sizes - 1)|"
    "grade_wide grade_standard largest - base >= 30|largest_bust_cm=v.quantize(largest, '0.1');"
    "range_cm=v.quantize(largest - base, '0.1')|Bust measurement range across the plus-size "
    "grade..",
    "plus-size-dart-distribution|dart_intake_cm waist_hip_difference_cm|"
    "dart:decimal:dart_intake_cm,difference:positive:waist_hip_difference_cm|share=pct(dart, "
    "difference)|dart_heavy dart_balanced share > 60|dart_share_pct=share;"
    "remaining_ease_cm=v.quantize(difference - dart, '0.1')|Dart intake share of the "
    "waist-to-hip difference..",
    "plus-size-sleeve-ease|sleeve_bicep_cm arm_circumference_cm ease_cm|"
    "sleeve:positive:sleeve_bicep_cm,arm:positive:arm_circumference_cm,ease:decimal:ease_cm|"
    "actual=sleeve - arm|sleeve_ease_held sleeve_tight actual >= ease|"
    "actual_ease_cm=v.quantize(actual, '0.1');margin_cm=v.quantize(actual - ease, '0.1')|"
    "Sleeve bicep ease over arm circumference..",
    "plus-size-hem-sweep|hem_sweep_cm hip_cm|hem:positive:hem_sweep_cm,hip:positive:hip_cm|-|"
    "hem_flared hem_straight hem > hip|flare_cm=v.quantize(hem - hip, '0.1');flare_pct=pct(hem "
    "- hip, hip)|Hem sweep flare beyond hip circumference..",
    "plus-size-panel-layout|fabric_width_cm panel_width_cm panels:i|"
    "fabric:positive:fabric_width_cm,panel:positive:panel_width_cm,panels:positive_int:panels|"
    "used=panel * panels|layout_fits layout_overflows used <= fabric|used_cm=v.quantize(used, "
    "'0.1');waste_cm=v.quantize(fabric - used, '0.1')|Pattern panels across fabric width for "
    "plus-size cutting..",
)

MATERNITY_PATTERN_CALCS: tuple[Calc, ...] = C.calcs
