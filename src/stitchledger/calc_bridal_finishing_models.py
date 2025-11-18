"""Bridal and occasion finishing arithmetic split from cloth finishing models."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
    "ski-powder-skirt|powder_skirt_cm waist_cm|"
    "a:positive:powder_skirt_cm,b:positive:waist_cm|-|powder_sealed powder_open a>=b|"
    "ease_cm=v.quantize(a - b, '0.1')|Powder skirt circumference ease over the waist.",
    "ski-boot-gaiter|gaiter_height_cm boot_height_cm|"
    "a:positive:gaiter_height_cm,b:positive:boot_height_cm|-|gaiter_seals gaiter_short a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Internal gaiter height against boot shaft height.",
    "bridal-train-proportion|train_length_m skirt_length_m|"
    "a:decimal:train_length_m,b:positive:skirt_length_m|-|train_cathedral train_chapel a>=b|"
    "train_ratio=v.quantize(a / b, '0.001')|"
    "Train length proportion of skirt length by style class.",
    "bridal-veil-length|veil_length_cm bride_height_cm|"
    "a:positive:veil_length_cm,b:positive:bride_height_cm|-|veil_floor veil_fingertip a>=b|"
    "veil_share_pct=pct(a, b)|Veil length against bride height for fingertip or floor class.",
    "bridal-satin-weight|satin_gsm:i required_gsm:i|"
    "a:positive_int+dec:satin_gsm,b:positive_int+dec:required_gsm|-|"
    "satin_structured satin_fluid a>=b|margin_gsm=a - b|"
    "Satin weight against the gown structure requirement.",
    "tailoring-lapel-proportion|lapel_width_cm chest_cm|"
    "a:positive:lapel_width_cm,b:positive:chest_cm|-|lapel_wide lapel_standard a>=9|"
    "lapel_share_pct=pct(a, b)|Lapel width proportion of chest measurement.",
    "tailoring-button-stance|button_stance_cm torso_cm|"
    "a:positive:button_stance_cm,b:positive:torso_cm|-|stance_high stance_low a<b/2|"
    "stance_share_pct=pct(a, b)|Button stance position as a share of torso length.",
    "tailoring-trouser-break|trouser_break_cm shoe_height_cm|"
    "a:decimal:trouser_break_cm,b:positive:shoe_height_cm|-|break_full break_no_break a>=b/2|"
    "break_ratio=v.quantize(a / b, '0.001')|Trouser hem break over the shoe.",
    "tailoring-vent-length|vent_length_cm jacket_length_cm|"
    "a:positive:vent_length_cm,b:positive:jacket_length_cm|-|vent_long vent_short a>=b/4|"
    "vent_share_pct=pct(a, b)|Side vent length share of jacket length.",
    "ski-pit-zip-ventilation|pit_zip_cm torso_cm|a:positive:pit_zip_cm,b:positive:torso_cm|-|"
    "vent_ample vent_limited a>=30|zip_share_pct=pct(a, b)|"
    "Underarm vent zip share of torso length.",
    "ski-cuff-adjustment|cuff_adjustment_cm wrist_cm|"
    "a:positive:cuff_adjustment_cm,b:positive:wrist_cm|-|cuff_adjusts cuff_fixed a>=b/4|"
    "adjustment_share_pct=pct(a, b)|Cuff adjustment range over glove wrist circumference.",
    "ski-bib-height|bib_height_cm torso_cm|a:positive:bib_height_cm,b:positive:torso_cm|-|"
    "bib_high bib_low a>=b/2|bib_share_pct=pct(a, b)|"
    "Bib trouser height share of torso for powder protection.",
    "bridal-beading-rate|beading_hours bead_count:i|hours:positive:beading_hours,"
    "beads:positive_int:bead_count|rate=Decimal(beads) / hours|beading_dense beading_standard "
    "rate >= 500|beads_per_hour=v.quantize(rate, '0.1')|Hand-beading rate from hours worked "
    "and beads applied..",
    "bridal-lace-applique|lace_metres applique_count:i motif_length_cm|"
    "lace:positive:lace_metres,count:positive_int:applique_count,"
    "motif:positive:motif_length_cm|needed=motif * count / 100|lace_sufficient lace_short lace "
    ">= needed|needed_metres=v.quantize(needed, '0.01');margin_metres=v.quantize(lace - needed,"
    " '0.01')|Lace applique motifs cut from the stated lace length..",
    "bridal-corsetry-boning|corsetry_bones:i bone_length_cm|bones:positive_int:corsetry_bones,"
    "length:positive:bone_length_cm|total=length * bones|corsetry_structured corsetry_light "
    "bones >= 12|total_boning_cm=v.quantize(total, '0.1')|Total boning length across the "
    "corsetry channels..",
    "bridal-bustle-load|bustle_points:i train_weight_kg|points:positive_int:bustle_points,"
    "weight:positive:train_weight_kg|per_point=weight / points|bustle_secure bustle_strained "
    "per_point <= Decimal('0.5')|kg_per_point=v.quantize(per_point, '0.001')|Train weight "
    "carried per bustle point..",
    "bridal-fitting-schedule|fitting_count:i alteration_hours|"
    "fittings:positive_int:fitting_count,hours:positive:alteration_hours|-|fittings_intensive "
    "fittings_standard fittings >= 4|hours_per_fitting=v.quantize(hours / fittings, '0.01')|"
    "Alteration hours per fitting across the schedule..",
    "tailoring-chest-ease|chest_cm jacket_chest_cm ease_cm|chest:positive:chest_cm,"
    "jacket:positive:jacket_chest_cm,ease:decimal:ease_cm|actual=jacket - chest|"
    "chest_ease_held chest_tight actual >= ease|actual_ease_cm=v.quantize(actual, '0.1');"
    "margin_cm=v.quantize(actual - ease, '0.1')|Jacket chest ease over body chest against the "
    "house ease..",
    "tailoring-shoulder-line|shoulder_cm jacket_shoulder_cm|shoulder:positive:shoulder_cm,"
    "jacket:positive:jacket_shoulder_cm|-|shoulder_extended shoulder_natural jacket > shoulder|"
    "extension_cm=v.quantize(jacket - shoulder, '0.1')|Jacket shoulder extension beyond the "
    "natural shoulder..",
    "tailoring-cuff-show|sleeve_length_cm shirt_cuff_cm|sleeve:positive:sleeve_length_cm,"
    "cuff:positive:shirt_cuff_cm|show=cuff - sleeve|cuff_shows cuff_hidden Decimal(1) <= show "
    "<= 2|show_cm=v.quantize(show, '0.1')|Shirt cuff showing beyond the jacket sleeve..",
    "tailoring-canvas-structure|canvas_layers:i chest_cm|layers:positive_int:canvas_layers,"
    "chest:positive:chest_cm|-|canvas_full canvas_half layers >= 3|layers=layers;"
    "chest_cm=v.quantize(chest, '0.1')|Canvas layers against chest size for structure class..",
    "ski-insulation-rating|insulation_gsm:i temperature_c:s|gsm:positive_int:insulation_gsm,"
    "temp:decimal:temperature_c|-|ski_warm ski_standard gsm >= 100 and temp <= -10|"
    "gsm_per_degree=v.quantize(Decimal(gsm) / max(abs(temp), Decimal(1)), '0.01')|Insulation "
    "weight against the rated temperature class..",
    "ski-helmet-hood-fit|helmet_circumference_cm hood_circumference_cm|"
    "helmet:positive:helmet_circumference_cm,hood:positive:hood_circumference_cm|-|"
    "hood_fits_helmet hood_tight hood >= helmet|clearance_cm=v.quantize(hood - helmet, '0.1')|"
    "Hood circumference clearance over the helmet..",
    "ski-pass-pocket|pocket_count:i pass_pocket_cm|pockets:positive_int:pocket_count,"
    "pass_pocket:positive:pass_pocket_cm|-|pass_ready pass_tight pass_pocket >= 9|"
    "pockets=pockets;margin_cm=v.quantize(pass_pocket - 9, '0.1')|Ski pass pocket provision "
    "and card fit..",
)

BRIDAL_FINISHING_CALCS: tuple[Calc, ...] = C.calcs
