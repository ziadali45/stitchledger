"""High-visibility workwear arithmetic: area, tape and luminance.

Visibility classes are area and retroreflection budgets;
each calculator states its measured quantity.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("quality")


C.models(
    "hivis-background-area|garment_area_m2 fluorescent_area_m2|"
    "garment:positive:garment_area_m2,fluorescent:positive:fluorescent_area_m2|"
    "share=fluorescent / garment * 100|hivis_class_area hivis_below_area fluorescent >= "
    "Decimal('0.8')|background_share_pct=v.quantize(share);"
    "fluorescent_area_m2=v.quantize(fluorescent, '0.001')|Fluorescent background area share of "
    "the garment surface..",
    "hivis-tape-length|tape_bands:i torso_circumference_m sleeve_bands:i "
    "sleeve_circumference_m|bands:positive_int:tape_bands,torso:positive:torso_circumference_m,"
    "sleeves:positive_int:sleeve_bands,sleeve:positive:sleeve_circumference_m|total=bands * "
    "torso + sleeves * sleeve|tape_extensive tape_standard total > 6|"
    "tape_length_m=v.quantize(total, '0.001');torso_tape_m=v.quantize(bands * torso, '0.001')|"
    "Reflective tape metres for torso and sleeve bands..",
    "hivis-tape-area|tape_length_m tape_width_mm|length:positive:tape_length_m,"
    "width:positive:tape_width_mm|area=length * width / 1000|tape_area_class3 tape_area_below "
    "area >= Decimal('0.2')|tape_area_m2=v.quantize(area, '0.001');"
    "tape_width_mm=v.quantize(width, '0.1')|Retroreflective tape area from length and band "
    "width..",
    "hivis-luminance-factor|measured_luminance reference_luminance|"
    "measured:positive:measured_luminance,reference:positive:reference_luminance|"
    "factor=measured / reference|luminance_bright luminance_dull factor >= Decimal('0.7')|"
    "luminance_factor=v.quantize(factor, '0.001');luminance_pct=v.quantize(factor * 100)|"
    "Luminance factor against the reference white standard..",
    "hivis-retro-coefficient|intensity_cd lux illuminance_area_m2|"
    "intensity:positive:intensity_cd,lux:positive:lux,area:positive:illuminance_area_m2|"
    "coefficient=intensity / (lux * area)|retro_bright retro_dim coefficient >= 330|"
    "retro_coefficient=v.quantize(coefficient, '0.1');intensity_cd=v.quantize(intensity, "
    "'0.1')|Coefficient of retroreflection from intensity and illuminance..",
    "hivis-wash-durability|initial_coefficient washed_coefficient cycles:i|"
    "initial:positive:initial_coefficient,washed:positive:washed_coefficient,"
    "cycles:positive_int:cycles|retained=washed / initial * 100;per_cycle=(100 - retained) / "
    "cycles|tape_durable tape_fading retained >= 80|retained_pct=v.quantize(retained);"
    "loss_per_cycle_pct=v.quantize(per_cycle, '0.001')|Retroreflection retained after wash "
    "cycles against initial..",
    "hivis-band-spacing|torso_length_cm bands:i band_width_cm|torso:positive:torso_length_cm,"
    "bands:positive_int:bands,width:positive:band_width_cm|covered=bands * width;gap=(torso - "
    "covered) / (bands + 1)|bands_spread bands_crowded gap >= 5|band_gap_cm=v.quantize(gap, "
    "'0.1');covered_length_cm=v.quantize(covered, '0.1')|Gap between reflective bands along "
    "the torso length..",
    "hivis-contrast-trim|trim_area_m2 garment_area_m2|trim:positive:trim_area_m2,"
    "garment:positive:garment_area_m2|share=trim / garment * 100|trim_prominent trim_minor "
    "share > 20|trim_share_pct=v.quantize(share);trim_area_m2=v.quantize(trim, '0.001')|"
    "Contrast trim share beside fluorescent background material..",
    "hivis-uv-exposure|uv_hours fade_bp_per_100h|hours:positive:uv_hours,"
    "rate:positive:fade_bp_per_100h|fade_bp=hours / 100 * rate|uv_faded uv_stable fade_bp > "
    "1500|fade_pct=v.quantize(fade_bp / 100);retained_pct=v.quantize(100 - fade_bp / 100)|"
    "Fluorescent fade share after stated ultraviolet exposure..",
    "hivis-tape-seam-strength|seam_force_n tape_width_mm|force:positive:seam_force_n,"
    "width:positive:tape_width_mm|per_mm=force / width|tape_seam_strong tape_seam_weak per_mm "
    ">= 3|strength_n_per_mm=v.quantize(per_mm, '0.001');seam_force_n=v.quantize(force, '0.1')|"
    "Tape seam strength per millimetre of tape width..",
    "hivis-segmented-tape|segment_mm gap_mm tape_length_m|segment:positive:segment_mm,"
    "gap:positive:gap_mm,length:positive:tape_length_m|coverage=segment / (segment + gap) * "
    "100;reflective_m=length * coverage / 100|segment_open segment_dense coverage < 70|"
    "coverage_pct=v.quantize(coverage);reflective_length_m=v.quantize(reflective_m, '0.001')|"
    "Segmented tape reflective coverage over its length..",
    "hivis-flame-tape|exposure_seconds char_length_mm limit_mm|"
    "seconds:positive:exposure_seconds,char:positive:char_length_mm,limit:positive:limit_mm|"
    "margin=limit - char;rate=char / seconds|flame_tape_pass flame_tape_fail margin >= 0|"
    "char_margin_mm=v.quantize(margin, '0.1');char_rate_mm_per_s=v.quantize(rate, '0.001')|"
    "Flame char length margin against the stated limit..",
    "hivis-rain-visibility|dry_coefficient wet_coefficient|dry:positive:dry_coefficient,"
    "wet:positive:wet_coefficient|retained=wet / dry * 100|rain_visible rain_dim retained >= "
    "75|wet_retained_pct=v.quantize(retained);wet_coefficient=v.quantize(wet, '0.1')|Wet "
    "retroreflection retained against dry performance..",
    "hivis-garment-class|background_m2 tape_m2|background:positive:background_m2,"
    "tape:positive:tape_m2|combined=background + tape|class_three_area below_class_three "
    "background >= Decimal('0.8') and tape >= Decimal('0.2')|"
    "combined_visible_m2=v.quantize(combined, '0.001');tape_share_pct=pct(tape, combined)|"
    "Combined visible area for garment class assessment..",
    "hivis-tape-cost|tape_length_m tape_cents_per_m garments:i|length:positive:tape_length_m,"
    "rate:positive:tape_cents_per_m,garments:positive_int:garments|each=length * rate;"
    "batch=each * garments|tape_cost_high tape_cost_standard each > 300|"
    "tape_cents_per_garment=v.quantize(each, '1');batch_tape_cents=v.quantize(batch, '1')|"
    "Reflective tape cost per garment and per batch..",
    "hivis-inspection-interval|wear_hours_per_week inspection_hours_limit|"
    "wear:positive:wear_hours_per_week,limit:positive:inspection_hours_limit|weeks=limit / "
    "wear|inspection_frequent inspection_annual weeks < 26|"
    "weeks_between_inspections=v.quantize(weeks, '0.1');"
    "inspections_per_year=v.quantize(Decimal(52) / weeks)|Weeks between hi-vis inspections at "
    "stated wear rate..",
)

HIVIS_MODELS_CALCS: tuple[Calc, ...] = C.calcs
