"""Bridal and occasion finishing arithmetic split from cloth finishing models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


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


@C("canvas_layers:i chest_cm")
def tailoring_canvas_structure(values: Values) -> CalcResult:
    """Canvas layers against chest size for structure class."""
    layers = values.positive_int("canvas_layers")
    chest = values.positive("chest_cm")
    return "canvas_full" if layers >= 3 else "canvas_half", {
        "layers": layers,
        "chest_cm": v.quantize(chest, "0.1"),
    }


@C("insulation_gsm:i temperature_c:s")
def ski_insulation_rating(values: Values) -> CalcResult:
    """Insulation weight against the rated temperature class."""
    gsm = values.positive_int("insulation_gsm")
    temp = values.decimal("temperature_c")
    return "ski_warm" if gsm >= 100 and temp <= -10 else "ski_standard", {
        "gsm_per_degree": v.quantize(Decimal(gsm) / max(abs(temp), Decimal(1)), "0.01")
    }


@C("helmet_circumference_cm hood_circumference_cm")
def ski_helmet_hood_fit(values: Values) -> CalcResult:
    """Hood circumference clearance over the helmet."""
    helmet = values.positive("helmet_circumference_cm")
    hood = values.positive("hood_circumference_cm")
    return "hood_fits_helmet" if hood >= helmet else "hood_tight", {
        "clearance_cm": v.quantize(hood - helmet, "0.1")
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


C.margins(
    "ski-powder-skirt|powder_skirt_cm waist_cm|"
    "powder_sealed|powder_open|ease_cm|0.1|"
    "Powder skirt circumference ease over the waist.",
    "ski-boot-gaiter|gaiter_height_cm boot_height_cm|"
    "gaiter_seals|gaiter_short|margin_cm|0.1|"
    "Internal gaiter height against boot shaft height.",
)


C.pairs(
    "bridal-train-proportion|train_length_m skirt_length_m|decimal,positive|"
    "train_cathedral train_chapel a>=b|train_ratio ratio 0.001|"
    "Train length proportion of skirt length by style class.",
    "bridal-veil-length|veil_length_cm bride_height_cm|positive,positive|"
    "veil_floor veil_fingertip a>=b|veil_share_pct pct -|"
    "Veil length against bride height for fingertip or floor class.",
    "bridal-satin-weight|satin_gsm:i required_gsm:i|positive_int,positive_int|"
    "satin_structured satin_fluid a>=b|margin_gsm diff -|"
    "Satin weight against the gown structure requirement.",
    "tailoring-lapel-proportion|lapel_width_cm chest_cm|positive,positive|"
    "lapel_wide lapel_standard a>=9|lapel_share_pct pct -|"
    "Lapel width proportion of chest measurement.",
    "tailoring-button-stance|button_stance_cm torso_cm|positive,positive|"
    "stance_high stance_low a<b/2|stance_share_pct pct -|"
    "Button stance position as a share of torso length.",
    "tailoring-trouser-break|trouser_break_cm shoe_height_cm|decimal,positive|"
    "break_full break_no_break a>=b/2|break_ratio ratio 0.001|"
    "Trouser hem break over the shoe.",
    "tailoring-vent-length|vent_length_cm jacket_length_cm|positive,positive|"
    "vent_long vent_short a>=b/4|vent_share_pct pct -|"
    "Side vent length share of jacket length.",
    "ski-pit-zip-ventilation|pit_zip_cm torso_cm|positive,positive|"
    "vent_ample vent_limited a>=30|zip_share_pct pct -|"
    "Underarm vent zip share of torso length.",
    "ski-cuff-adjustment|cuff_adjustment_cm wrist_cm|positive,positive|"
    "cuff_adjusts cuff_fixed a>=b/4|adjustment_share_pct pct -|"
    "Cuff adjustment range over glove wrist circumference.",
    "ski-bib-height|bib_height_cm torso_cm|positive,positive|bib_high bib_low a>=b/2|"
    "bib_share_pct pct -|"
    "Bib trouser height share of torso for powder protection.",
)

BRIDAL_FINISHING_CALCS: tuple[Calc, ...] = C.calcs
