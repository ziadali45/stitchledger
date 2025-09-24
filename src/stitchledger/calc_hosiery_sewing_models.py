"""Hosiery and sleepwear sewing arithmetic split from sewing operations models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("denier:i filaments:i")
def hosiery_denier_per_filament(values: Values) -> CalcResult:
    """Denier per filament from yarn denier and filament count."""
    denier = values.positive_int("denier")
    filaments = values.positive_int("filaments")
    dpf = Decimal(denier) / filaments
    return "microfibre" if dpf < 1 else "standard_filament", {
        "denier_per_filament": v.quantize(dpf, "0.001")
    }


@C("courses:i machine_speed_rpm:i feeders:i")
def hosiery_knit_time(values: Values) -> CalcResult:
    """Knitting minutes from courses, machine speed and feeder count."""
    courses = values.positive_int("courses")
    speed = values.positive_int("machine_speed_rpm")
    feeders = values.positive_int("feeders")
    minutes = Decimal(courses) / (speed * feeders)
    return "knit_fast" if minutes <= 3 else "knit_slow", {
        "minutes_per_sock": v.quantize(minutes, "0.01"),
        "pairs_per_hour": v.quantize(Decimal(30) / minutes, "0.1"),
    }


@C("leg_length_cm foot_length_cm size_step_cm")
def hosiery_size_grading(values: Values) -> CalcResult:
    """Leg-to-foot proportion against the grading step."""
    leg = values.positive("leg_length_cm")
    foot = values.positive("foot_length_cm")
    step = values.positive("size_step_cm")
    return "proportion_standard" if leg >= foot else "proportion_short_leg", {
        "leg_foot_ratio": v.quantize(leg / foot, "0.001"),
        "size_step_cm": v.quantize(step, "0.1"),
    }


@C("elastic_power_cn required_cn")
def hosiery_welt_grip(values: Values) -> CalcResult:
    """Welt elastic power against the stay-up requirement."""
    power = values.positive("elastic_power_cn")
    required = values.positive("required_cn")
    return "welt_holds" if power >= required else "welt_slips", {
        "margin_cn": v.quantize(power - required, "0.1")
    }


@C("toe_seam_mm thickness_limit_mm")
def hosiery_toe_seam(values: Values) -> CalcResult:
    """Toe seam thickness against the comfort limit."""
    seam = values.positive("toe_seam_mm")
    limit = values.positive("thickness_limit_mm")
    return "toe_flat" if seam <= limit else "toe_ridge", {
        "margin_mm": v.quantize(limit - seam, "0.01")
    }


@C("boarded_length_cm spec_length_cm tolerance_cm")
def hosiery_boarding_length(values: Values) -> CalcResult:
    """Boarded leg length against specification within tolerance."""
    boarded = values.positive("boarded_length_cm")
    spec = values.positive("spec_length_cm")
    tolerance = values.positive("tolerance_cm")
    return "boarding_held" if abs(boarded - spec) <= tolerance else "boarding_off", {
        "deviation_cm": v.quantize(boarded - spec, "0.1")
    }


@C("pairs:i dye_liquor_litres_per_pair")
def hosiery_dye_liquor(values: Values) -> CalcResult:
    """Dye liquor volume for the pair count at the stated ratio."""
    pairs = values.positive_int("pairs")
    per_pair = values.positive("dye_liquor_litres_per_pair")
    total = per_pair * pairs
    return "dye_bulk" if total > 1000 else "dye_standard", {
        "total_litres": v.quantize(total, "0.1")
    }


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


@C("fabric_gsm:i tog_rating")
def sleepwear_warmth_weight(values: Values) -> CalcResult:
    """Sleepwear warmth tog per fabric weight."""
    gsm = values.positive_int("fabric_gsm")
    tog = values.decimal("tog_rating")
    return "sleep_warm" if tog >= 2 else "sleep_light", {
        "tog_per_100gsm": v.quantize(tog * 100 / gsm, "0.01")
    }


@C("waistband_pressure_cn limit_cn")
def sleepwear_waistband_pressure(values: Values) -> CalcResult:
    """Pyjama waistband pressure against the comfort limit."""
    pressure = values.positive("waistband_pressure_cn")
    limit = values.positive("limit_cn")
    return "waistband_comfortable" if pressure <= limit else "waistband_tight", {
        "margin_cn": v.quantize(limit - pressure, "0.1")
    }


@C("button_spacing_cm placket_length_cm")
def sleepwear_button_spacing(values: Values) -> CalcResult:
    """Buttons required along the pyjama placket at stated spacing."""
    spacing = values.positive("button_spacing_cm")
    placket = values.positive("placket_length_cm")
    buttons = int(placket / spacing) + 1
    return "buttons_dense" if spacing < 8 else "buttons_standard", {"buttons": buttons}


@C("piping_metres garment_metres")
def sleepwear_piping_share(values: Values) -> CalcResult:
    """Piping metres as a share of garment fabric metres."""
    piping = values.decimal("piping_metres")
    garment = values.positive("garment_metres")
    return "piping_trimmed" if piping > 0 else "piping_plain", {
        "piping_share_pct": pct(piping, garment)
    }


@C("cuff_rib_cm sleeve_length_cm")
def sleepwear_cuff_rib(values: Values) -> CalcResult:
    """Rib cuff share of sleeve length."""
    rib = values.positive("cuff_rib_cm")
    sleeve = values.positive("sleeve_length_cm")
    return "cuff_long" if rib >= 8 else "cuff_standard", {"rib_share_pct": pct(rib, sleeve)}


@C("drawcord_length_cm waist_cm")
def sleepwear_drawcord(values: Values) -> CalcResult:
    """Drawcord tails beyond waist circumference, per side."""
    cord = values.positive("drawcord_length_cm")
    waist = values.positive("waist_cm")
    tail = (cord - waist) / 2
    return "cord_tails_long" if tail >= 15 else "cord_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("flame_spread_seconds:i required_seconds:i")
def sleepwear_flame_spread(values: Values) -> CalcResult:
    """Flame spread time against the sleepwear requirement."""
    seconds = values.positive_int("flame_spread_seconds")
    required = values.positive_int("required_seconds")
    return "flame_held" if seconds >= required else "flame_fast", {
        "margin_seconds": seconds - required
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


@C("tutu_layers:i layer_length_cm")
def dance_tutu_layers(values: Values) -> CalcResult:
    """Tutu layer count and total tulle length."""
    layers = values.positive_int("tutu_layers")
    length = values.positive("layer_length_cm")
    return "tutu_full" if layers >= 8 else "tutu_light", {
        "total_tulle_cm": v.quantize(length * layers, "0.1")
    }


@C("leotard_stretch_bp:bp required_bp:bp")
def dance_leotard_stretch(values: Values) -> CalcResult:
    """Leotard fabric stretch against movement requirement."""
    stretch = values.integer("leotard_stretch_bp")
    required = values.integer("required_bp")
    return "stretch_held" if stretch >= required else "stretch_restricts", {
        "margin_bp": stretch - required
    }


@C("pointe_ribbon_cm ankle_cm wraps:i")
def dance_pointe_ribbon(values: Values) -> CalcResult:
    """Pointe shoe ribbon tails after ankle wraps."""
    ribbon = values.positive("pointe_ribbon_cm")
    ankle = values.positive("ankle_cm")
    wraps = values.positive_int("wraps")
    tail = (ribbon - ankle * wraps) / 2
    return "ribbon_tails_long" if tail >= 10 else "ribbon_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("skirt_sweep_cm waist_cm")
def dance_skirt_sweep(values: Values) -> CalcResult:
    """Dance skirt hem sweep flare beyond waist."""
    sweep = values.positive("skirt_sweep_cm")
    waist = values.positive("waist_cm")
    return "skirt_flared" if sweep >= waist * 3 else "skirt_straight", {
        "sweep_ratio": v.quantize(sweep / waist, "0.001")
    }


@C("warmup_weight_g body_weight_kg")
def dance_warmup_weight(values: Values) -> CalcResult:
    """Warm-up garment weight share of body weight."""
    garment = values.positive("warmup_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(garment, body * 1000)
    return "warmup_heavy" if share > 2 else "warmup_light", {"share_pct": share}


@C("tights_denier:i required_denier:i")
def dance_tights_denier(values: Values) -> CalcResult:
    """Dance tights denier against durability requirement."""
    denier = values.positive_int("tights_denier")
    required = values.positive_int("required_denier")
    return "tights_durable" if denier >= required else "tights_fragile", {
        "margin_denier": denier - required
    }


@C("costume_change_seconds:i allowed_seconds:i")
def dance_quick_change(values: Values) -> CalcResult:
    """Quick-change time against the allowed interval."""
    seconds = values.positive_int("costume_change_seconds")
    allowed = values.positive_int("allowed_seconds")
    return "change_made" if seconds <= allowed else "change_missed", {
        "margin_seconds": allowed - seconds
    }


@C("seam_strain_bp:bp limit_bp:bp")
def dance_seam_strain(values: Values) -> CalcResult:
    """Costume seam strain at full extension against limit."""
    strain = values.integer("seam_strain_bp")
    limit = values.integer("limit_bp")
    return "seam_holds" if strain <= limit else "seam_strains", {"margin_bp": limit - strain}


HOSIERY_SEWING_CALCS: tuple[Calc, ...] = C.calcs
