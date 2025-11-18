"""Hosiery and sleepwear sewing arithmetic split from sewing operations models."""

from __future__ import annotations

from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("defects:i inspected_pairs:i limit_bp:bp")
def hosiery_defect_rate(values: Values) -> CalcResult:
    """Knitting defect rate against the hosiery quality limit."""
    defects = values.nonnegative_int("defects")
    inspected = values.positive_int("inspected_pairs")
    limit = values.integer("limit_bp")
    rate_bp = defects * 10000 // inspected
    return "hosiery_held" if rate_bp <= limit else "hosiery_rejected", {
        "defect_rate_bp": rate_bp,
        "margin_bp": limit - rate_bp,
    }


@C("set_pieces:i garments:i")
def sleepwear_set_completeness(values: Values) -> CalcResult:
    """Pieces per sleepwear set across the garment count."""
    pieces = values.positive_int("set_pieces")
    garments = values.positive_int("garments")
    return "set_complete" if garments % pieces == 0 else "set_incomplete", {
        "sets": garments // pieces,
        "remainder": garments % pieces,
    }


C.models(
    "hosiery-welt-grip|elastic_power_cn required_cn|"
    "a:positive:elastic_power_cn,b:positive:required_cn|-|welt_holds welt_slips a>=b|"
    "margin_cn=v.quantize(a - b, '0.1')|Welt elastic power against the stay-up requirement.",
    "dance-leotard-stretch|leotard_stretch_bp:bp required_bp:bp|"
    "a:integer+dec:leotard_stretch_bp,b:integer+dec:required_bp|-|"
    "stretch_held stretch_restricts a>=b|margin_bp=a - b|"
    "Leotard fabric stretch against movement requirement.",
    "sleepwear-piping-share|piping_metres garment_metres|"
    "a:decimal:piping_metres,b:positive:garment_metres|-|piping_trimmed piping_plain a>0|"
    "piping_share_pct=pct(a, b)|Piping metres as a share of garment fabric metres.",
    "sleepwear-cuff-rib|cuff_rib_cm sleeve_length_cm|"
    "a:positive:cuff_rib_cm,b:positive:sleeve_length_cm|-|cuff_long cuff_standard a>=8|"
    "rib_share_pct=pct(a, b)|Rib cuff share of sleeve length.",
    "sleepwear-flame-spread|flame_spread_seconds:i required_seconds:i|"
    "a:positive_int+dec:flame_spread_seconds,b:positive_int+dec:required_seconds|-|"
    "flame_held flame_fast a>=b|margin_seconds=a - b|"
    "Flame spread time against the sleepwear requirement.",
    "dance-skirt-sweep|skirt_sweep_cm waist_cm|a:positive:skirt_sweep_cm,b:positive:waist_cm|"
    "-|skirt_flared skirt_straight a>=b*3|sweep_ratio=v.quantize(a / b, '0.001')|"
    "Dance skirt hem sweep flare beyond waist.",
    "dance-tights-denier|tights_denier:i required_denier:i|"
    "a:positive_int+dec:tights_denier,b:positive_int+dec:required_denier|-|"
    "tights_durable tights_fragile a>=b|margin_denier=a - b|"
    "Dance tights denier against durability requirement.",
    "hosiery-denier-per-filament|denier:i filaments:i|denier:positive_int:denier,"
    "filaments:positive_int:filaments|dpf=Decimal(denier) / filaments|microfibre "
    "standard_filament dpf < 1|denier_per_filament=v.quantize(dpf, '0.001')|Denier per "
    "filament from yarn denier and filament count..",
    "hosiery-knit-time|courses:i machine_speed_rpm:i feeders:i|courses:positive_int:courses,"
    "speed:positive_int:machine_speed_rpm,feeders:positive_int:feeders|"
    "minutes=Decimal(courses) / (speed * feeders)|knit_fast knit_slow minutes <= 3|"
    "minutes_per_sock=v.quantize(minutes, '0.01');pairs_per_hour=v.quantize(Decimal(30) / "
    "minutes, '0.1')|Knitting minutes from courses, machine speed and feeder count..",
    "hosiery-size-grading|leg_length_cm foot_length_cm size_step_cm|leg:positive:leg_length_cm,"
    "foot:positive:foot_length_cm,step:positive:size_step_cm|-|proportion_standard "
    "proportion_short_leg leg >= foot|leg_foot_ratio=v.quantize(leg / foot, '0.001');"
    "size_step_cm=v.quantize(step, '0.1')|Leg-to-foot proportion against the grading step..",
    "hosiery-toe-seam|toe_seam_mm thickness_limit_mm|seam:positive:toe_seam_mm,"
    "limit:positive:thickness_limit_mm|-|toe_flat toe_ridge seam <= limit|"
    "margin_mm=v.quantize(limit - seam, '0.01')|Toe seam thickness against the comfort limit..",
    "hosiery-boarding-length|boarded_length_cm spec_length_cm tolerance_cm|"
    "boarded:positive:boarded_length_cm,spec:positive:spec_length_cm,"
    "tolerance:positive:tolerance_cm|-|boarding_held boarding_off abs(boarded - spec) <= "
    "tolerance|deviation_cm=v.quantize(boarded - spec, '0.1')|Boarded leg length against "
    "specification within tolerance..",
    "hosiery-dye-liquor|pairs:i dye_liquor_litres_per_pair|pairs:positive_int:pairs,"
    "per_pair:positive:dye_liquor_litres_per_pair|total=per_pair * pairs|dye_bulk dye_standard "
    "total > 1000|total_litres=v.quantize(total, '0.1')|Dye liquor volume for the pair count "
    "at the stated ratio..",
    "sleepwear-warmth-weight|fabric_gsm:i tog_rating|gsm:positive_int:fabric_gsm,"
    "tog:decimal:tog_rating|-|sleep_warm sleep_light tog >= 2|tog_per_100gsm=v.quantize(tog * "
    "100 / gsm, '0.01')|Sleepwear warmth tog per fabric weight..",
    "sleepwear-waistband-pressure|waistband_pressure_cn limit_cn|"
    "pressure:positive:waistband_pressure_cn,limit:positive:limit_cn|-|waistband_comfortable "
    "waistband_tight pressure <= limit|margin_cn=v.quantize(limit - pressure, '0.1')|Pyjama "
    "waistband pressure against the comfort limit..",
    "sleepwear-button-spacing|button_spacing_cm placket_length_cm|"
    "spacing:positive:button_spacing_cm,placket:positive:placket_length_cm|buttons=int(placket "
    "/ spacing) + 1|buttons_dense buttons_standard spacing < 8|buttons=buttons|Buttons "
    "required along the pyjama placket at stated spacing..",
    "sleepwear-drawcord|drawcord_length_cm waist_cm|cord:positive:drawcord_length_cm,"
    "waist:positive:waist_cm|tail=(cord - waist) / 2|cord_tails_long cord_tails_short tail >= "
    "15|tail_cm=v.quantize(tail, '0.1')|Drawcord tails beyond waist circumference, per side..",
    "dance-tutu-layers|tutu_layers:i layer_length_cm|layers:positive_int:tutu_layers,"
    "length:positive:layer_length_cm|-|tutu_full tutu_light layers >= 8|"
    "total_tulle_cm=v.quantize(length * layers, '0.1')|Tutu layer count and total tulle "
    "length..",
    "dance-pointe-ribbon|pointe_ribbon_cm ankle_cm wraps:i|ribbon:positive:pointe_ribbon_cm,"
    "ankle:positive:ankle_cm,wraps:positive_int:wraps|tail=(ribbon - ankle * wraps) / 2|"
    "ribbon_tails_long ribbon_tails_short tail >= 10|tail_cm=v.quantize(tail, '0.1')|Pointe "
    "shoe ribbon tails after ankle wraps..",
    "dance-warmup-weight|warmup_weight_g body_weight_kg|garment:positive:warmup_weight_g,"
    "body:positive:body_weight_kg|share=pct(garment, body * 1000)|warmup_heavy warmup_light "
    "share > 2|share_pct=share|Warm-up garment weight share of body weight..",
    "dance-quick-change|costume_change_seconds:i allowed_seconds:i|"
    "seconds:positive_int:costume_change_seconds,allowed:positive_int:allowed_seconds|-|"
    "change_made change_missed seconds <= allowed|margin_seconds=allowed - seconds|"
    "Quick-change time against the allowed interval..",
    "dance-seam-strain|seam_strain_bp:bp limit_bp:bp|strain:integer:seam_strain_bp,"
    "limit:integer:limit_bp|-|seam_holds seam_strains strain <= limit|margin_bp=limit - strain|"
    "Costume seam strain at full extension against limit..",
)

HOSIERY_SEWING_CALCS: tuple[Calc, ...] = C.calcs
