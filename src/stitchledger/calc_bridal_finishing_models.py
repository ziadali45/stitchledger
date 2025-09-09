"""Bridal and occasion finishing arithmetic split from cloth finishing models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("train_length_m skirt_length_m")
def bridal_train_proportion(values: Values) -> CalcResult:
    """Train length proportion of skirt length by style class."""
    train = values.decimal("train_length_m")
    skirt = values.positive("skirt_length_m")
    return "train_cathedral" if train >= skirt else "train_chapel", {
        "train_ratio": v.quantize(train / skirt, "0.001")
    }


@C("veil_length_cm bride_height_cm")
def bridal_veil_length(values: Values) -> CalcResult:
    """Veil length against bride height for fingertip or floor class."""
    veil = values.positive("veil_length_cm")
    height = values.positive("bride_height_cm")
    return "veil_floor" if veil >= height else "veil_fingertip", {
        "veil_share_pct": pct(veil, height)
    }


@C("beading_hours bead_count:i")
def bridal_beading_rate(values: Values) -> CalcResult:
    """Hand-beading rate from hours worked and beads applied."""
    hours = values.positive("beading_hours")
    beads = values.positive_int("bead_count")
    rate = Decimal(beads) / hours
    return "beading_dense" if rate >= 500 else "beading_standard", {
        "beads_per_hour": v.quantize(rate, "0.1")
    }


@C("lace_metres applique_count:i motif_length_cm")
def bridal_lace_applique(values: Values) -> CalcResult:
    """Lace applique motifs cut from the stated lace length."""
    lace = values.positive("lace_metres")
    count = values.positive_int("applique_count")
    motif = values.positive("motif_length_cm")
    needed = motif * count / 100
    return "lace_sufficient" if lace >= needed else "lace_short", {
        "needed_metres": v.quantize(needed, "0.01"),
        "margin_metres": v.quantize(lace - needed, "0.01"),
    }


@C("corsetry_bones:i bone_length_cm")
def bridal_corsetry_boning(values: Values) -> CalcResult:
    """Total boning length across the corsetry channels."""
    bones = values.positive_int("corsetry_bones")
    length = values.positive("bone_length_cm")
    total = length * bones
    return "corsetry_structured" if bones >= 12 else "corsetry_light", {
        "total_boning_cm": v.quantize(total, "0.1")
    }


@C("bustle_points:i train_weight_kg")
def bridal_bustle_load(values: Values) -> CalcResult:
    """Train weight carried per bustle point."""
    points = values.positive_int("bustle_points")
    weight = values.positive("train_weight_kg")
    per_point = weight / points
    return "bustle_secure" if per_point <= Decimal("0.5") else "bustle_strained", {
        "kg_per_point": v.quantize(per_point, "0.001")
    }


@C("fitting_count:i alteration_hours")
def bridal_fitting_schedule(values: Values) -> CalcResult:
    """Alteration hours per fitting across the schedule."""
    fittings = values.positive_int("fitting_count")
    hours = values.positive("alteration_hours")
    return "fittings_intensive" if fittings >= 4 else "fittings_standard", {
        "hours_per_fitting": v.quantize(hours / fittings, "0.01")
    }


@C("satin_gsm:i required_gsm:i")
def bridal_satin_weight(values: Values) -> CalcResult:
    """Satin weight against the gown structure requirement."""
    gsm = values.positive_int("satin_gsm")
    required = values.positive_int("required_gsm")
    return "satin_structured" if gsm >= required else "satin_fluid", {"margin_gsm": gsm - required}


@C("chest_cm jacket_chest_cm ease_cm")
def tailoring_chest_ease(values: Values) -> CalcResult:
    """Jacket chest ease over body chest against the house ease."""
    chest = values.positive("chest_cm")
    jacket = values.positive("jacket_chest_cm")
    ease = values.decimal("ease_cm")
    actual = jacket - chest
    return "chest_ease_held" if actual >= ease else "chest_tight", {
        "actual_ease_cm": v.quantize(actual, "0.1"),
        "margin_cm": v.quantize(actual - ease, "0.1"),
    }


@C("shoulder_cm jacket_shoulder_cm")
def tailoring_shoulder_line(values: Values) -> CalcResult:
    """Jacket shoulder extension beyond the natural shoulder."""
    shoulder = values.positive("shoulder_cm")
    jacket = values.positive("jacket_shoulder_cm")
    return "shoulder_extended" if jacket > shoulder else "shoulder_natural", {
        "extension_cm": v.quantize(jacket - shoulder, "0.1")
    }


@C("sleeve_length_cm shirt_cuff_cm")
def tailoring_cuff_show(values: Values) -> CalcResult:
    """Shirt cuff showing beyond the jacket sleeve."""
    sleeve = values.positive("sleeve_length_cm")
    cuff = values.positive("shirt_cuff_cm")
    show = cuff - sleeve
    return "cuff_shows" if Decimal(1) <= show <= 2 else "cuff_hidden", {
        "show_cm": v.quantize(show, "0.1")
    }


@C("lapel_width_cm chest_cm")
def tailoring_lapel_proportion(values: Values) -> CalcResult:
    """Lapel width proportion of chest measurement."""
    lapel = values.positive("lapel_width_cm")
    chest = values.positive("chest_cm")
    return "lapel_wide" if lapel >= 9 else "lapel_standard", {"lapel_share_pct": pct(lapel, chest)}


@C("button_stance_cm torso_cm")
def tailoring_button_stance(values: Values) -> CalcResult:
    """Button stance position as a share of torso length."""
    stance = values.positive("button_stance_cm")
    torso = values.positive("torso_cm")
    return "stance_high" if stance < torso / 2 else "stance_low", {
        "stance_share_pct": pct(stance, torso)
    }


@C("trouser_break_cm shoe_height_cm")
def tailoring_trouser_break(values: Values) -> CalcResult:
    """Trouser hem break over the shoe."""
    break_cm = values.decimal("trouser_break_cm")
    shoe = values.positive("shoe_height_cm")
    return "break_full" if break_cm >= shoe / 2 else "break_no_break", {
        "break_ratio": v.quantize(break_cm / shoe, "0.001")
    }


@C("canvas_layers:i chest_cm")
def tailoring_canvas_structure(values: Values) -> CalcResult:
    """Canvas layers against chest size for structure class."""
    layers = values.positive_int("canvas_layers")
    chest = values.positive("chest_cm")
    return "canvas_full" if layers >= 3 else "canvas_half", {
        "layers": layers,
        "chest_cm": v.quantize(chest, "0.1"),
    }


@C("vent_length_cm jacket_length_cm")
def tailoring_vent_length(values: Values) -> CalcResult:
    """Side vent length share of jacket length."""
    vent = values.positive("vent_length_cm")
    jacket = values.positive("jacket_length_cm")
    return "vent_long" if vent >= jacket / 4 else "vent_short", {
        "vent_share_pct": pct(vent, jacket)
    }


@C("insulation_gsm:i temperature_c:s")
def ski_insulation_rating(values: Values) -> CalcResult:
    """Insulation weight against the rated temperature class."""
    gsm = values.positive_int("insulation_gsm")
    temp = values.decimal("temperature_c")
    return "ski_warm" if gsm >= 100 and temp <= -10 else "ski_standard", {
        "gsm_per_degree": v.quantize(Decimal(gsm) / max(abs(temp), Decimal(1)), "0.01")
    }


@C("powder_skirt_cm waist_cm")
def ski_powder_skirt(values: Values) -> CalcResult:
    """Powder skirt circumference ease over the waist."""
    skirt = values.positive("powder_skirt_cm")
    waist = values.positive("waist_cm")
    return "powder_sealed" if skirt >= waist else "powder_open", {
        "ease_cm": v.quantize(skirt - waist, "0.1")
    }


@C("pit_zip_cm torso_cm")
def ski_pit_zip_ventilation(values: Values) -> CalcResult:
    """Underarm vent zip share of torso length."""
    zip_cm = values.positive("pit_zip_cm")
    torso = values.positive("torso_cm")
    return "vent_ample" if zip_cm >= 30 else "vent_limited", {"zip_share_pct": pct(zip_cm, torso)}


@C("helmet_circumference_cm hood_circumference_cm")
def ski_helmet_hood_fit(values: Values) -> CalcResult:
    """Hood circumference clearance over the helmet."""
    helmet = values.positive("helmet_circumference_cm")
    hood = values.positive("hood_circumference_cm")
    return "hood_fits_helmet" if hood >= helmet else "hood_tight", {
        "clearance_cm": v.quantize(hood - helmet, "0.1")
    }


@C("gaiter_height_cm boot_height_cm")
def ski_boot_gaiter(values: Values) -> CalcResult:
    """Internal gaiter height against boot shaft height."""
    gaiter = values.positive("gaiter_height_cm")
    boot = values.positive("boot_height_cm")
    return "gaiter_seals" if gaiter >= boot else "gaiter_short", {
        "margin_cm": v.quantize(gaiter - boot, "0.1")
    }


@C("pocket_count:i pass_pocket_cm")
def ski_pass_pocket(values: Values) -> CalcResult:
    """Ski pass pocket provision and card fit."""
    pockets = values.positive_int("pocket_count")
    pass_pocket = values.positive("pass_pocket_cm")
    return "pass_ready" if pass_pocket >= 9 else "pass_tight", {
        "pockets": pockets,
        "margin_cm": v.quantize(pass_pocket - 9, "0.1"),
    }


@C("cuff_adjustment_cm wrist_cm")
def ski_cuff_adjustment(values: Values) -> CalcResult:
    """Cuff adjustment range over glove wrist circumference."""
    adjustment = values.positive("cuff_adjustment_cm")
    wrist = values.positive("wrist_cm")
    return "cuff_adjusts" if adjustment >= wrist / 4 else "cuff_fixed", {
        "adjustment_share_pct": pct(adjustment, wrist)
    }


@C("bib_height_cm torso_cm")
def ski_bib_height(values: Values) -> CalcResult:
    """Bib trouser height share of torso for powder protection."""
    bib = values.positive("bib_height_cm")
    torso = values.positive("torso_cm")
    return "bib_high" if bib >= torso / 2 else "bib_low", {"bib_share_pct": pct(bib, torso)}


BRIDAL_FINISHING_CALCS: tuple[Calc, ...] = C.calcs
