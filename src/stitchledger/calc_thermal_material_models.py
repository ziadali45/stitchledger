"""Thermal and sailing material arithmetic split from material models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("seam_count:i flatlock_share_bp:bp")
def thermal_seam_comfort(values: Values) -> CalcResult:
    """Flatlock share of seams against skin-contact comfort."""
    seams = values.positive_int("seam_count")
    share = values.integer("flatlock_share_bp")
    return "seams_flat" if share >= 8000 else "seams_raised", {
        "flatlock_seams": seams * share // 10000,
        "share_pct": v.quantize(Decimal(share) / 100, "0.01"),
    }


@C("fin_count:i board_type:t")
def surfing_fin_setup(values: Values) -> CalcResult:
    """Fin count against board type setup."""
    fins = values.positive_int("fin_count")
    board = str(values["board_type"])
    expected = {"thruster": 3, "quad": 4, "single": 1}.get(board, 3)
    return "fin_setup_matched" if fins == expected else "fin_setup_off", {"expected_fins": expected}


C.pairs(
    "thermal-cuff-length|cuff_length_cm wrist_cm|positive,positive|"
    "cuff_covers cuff_short a>=b|margin_cm diff 0.1|"
    "Thumbhole cuff length beyond the wrist measurement.",
    "glove-length-fit|glove_length_cm hand_length_cm|positive,positive|"
    "glove_fits glove_short a>=b|ease_cm diff 0.1|Glove length ease over hand length.",
    "fishing-fly-box-pocket|jacket_pocket_depth_cm fly_box_cm|positive,positive|"
    "box_fits box_protrudes a>=b|margin_cm diff 0.1|Jacket pocket depth against fly box size.",
    "surfing-leash-length|leash_length_m board_length_m|positive,positive|"
    "leash_matched leash_short a>=b|margin_m diff 0.01|Leash length against board length.",
    "sailing-lifejacket-buoyancy|lifejacket_buoyancy_n required_n|positive,positive|"
    "buoyancy_held buoyancy_low a>=b|margin_n diff 0.1|"
    "Lifejacket buoyancy against offshore requirement.",
    "sailing-rope-glove|glove_grip_cn rope_tension_cn|positive,positive|"
    "rope_held rope_slips a>=b|margin_cn diff 0.1|Sailing glove grip against rope tension.",
    "sailing-dry-bag|dry_bag_volume_litres gear_volume_litres|positive,positive|"
    "gear_fits gear_overflows a>=b|margin_litres diff 0.1|Dry bag volume against gear volume.",
    "sailing-hat-retainer|hat_retainer_cm head_circumference_cm|positive,positive|"
    "hat_retained hat_lost a>=b|margin_cm diff 0.1|"
    "Hat retainer cord length against head circumference.",
    "fishing-sun-protection|sun_protection_bp:bp required_bp:bp|integer,integer|"
    "sun_held sun_exposed a>=b|margin_bp diff -|"
    "Sun protection share against the exposure requirement.",
    "climbing-trouser-stretch|trouser_stretch_bp:bp required_bp:bp|integer,integer|"
    "step_free step_restricted a>=b|margin_bp diff -|"
    "Climbing trouser stretch against high-step requirement.",
    "hat-brim-shade|brim_width_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Hat brim width against face width for shade coverage.",
    "fishing-wader-height|wader_height_cm water_depth_cm|positive,positive|"
    "wader_dry wader_floods a>b|clearance_cm diff 0.1|"
    "Wader height clearance above wading depth.",
    "fishing-rain-shell|rain_jacket_head_mm:i required_mm:i|positive_int,positive_int|"
    "shell_held shell_leaks a>=b|margin_mm diff -|"
    "Rain shell hydrostatic head against the requirement.",
    "fishing-glove-dexterity|glove_finger_openings:i dexterity_required:i|"
    "nonnegative_int,positive_int|dexterity_held dexterity_limited a>=b|margin diff -|"
    "Fingerless glove openings against dexterity need.",
    "climbing-shoe-downturn|shoe_downturn_mm required_mm|decimal,positive|"
    "downturn_aggressive downturn_flat a>=b|margin_mm diff 0.01|"
    "Climbing shoe downturn against route requirement.",
    "climbing-chalk-bag|chalk_bag_volume_ml chalk_g|positive,positive|"
    "chalk_ample chalk_tight a>=b*4|ml_per_gram ratio 0.01|"
    "Chalk bag volume against chalk carried.",
    "climbing-quickdraw-count|quickdraw_count:i route_bolts:i|positive_int,positive_int|"
    "draws_ample draws_short a>=b+2|margin diff -|"
    "Quickdraws carried against route bolt count.",
    "climbing-approach-grip|approach_shoe_grip required_grip|decimal,positive|"
    "grip_held grip_slips a>=b|margin diff 0.001|"
    "Approach shoe grip coefficient against scramble requirement.",
    "surfing-rashguard-upf|rashguard_upf:i required_upf:i|positive_int,positive_int|"
    "upf_held upf_low a>=b|margin diff -|"
    "Rashguard UPF rating against sun requirement.",
    "surfing-reef-booties|bootie_thickness_mm reef_sharpness:i|positive,positive_int|"
    "booties_held booties_cut a>=b|margin_mm diff 0.01|"
    "Reef bootie sole thickness against reef sharpness.",
    "sailing-foul-weather|foul_weather_head_mm:i required_mm:i|positive_int,positive_int|"
    "foulies_held foulies_leak a>=b|margin_mm diff -|"
    "Foul weather gear hydrostatic head against requirement.",
    "sailing-deck-shoe-grip|deck_shoe_grip required_grip|decimal,positive|"
    "grip_held grip_slips a>=b|margin diff 0.001|"
    "Deck shoe wet grip coefficient against requirement.",
    "sailing-salopette-height|salopette_height_cm torso_cm|positive,positive|"
    "bib_high bib_low a>=b/2|bib_share_pct pct -|"
    "Salopette bib height share of torso.",
)


C.models(
    "thermal-tog-per-weight|fabric_gsm:i tog_rating|gsm:positive_int:fabric_gsm,"
    "tog:decimal:tog_rating|-|thermal_efficient thermal_heavy tog * 100 >= gsm|"
    "tog_per_100gsm=v.quantize(tog * 100 / gsm, '0.01')|Insulation tog per fabric weight for "
    "base-layer comparison..",
    "thermal-merino-share|merino_share_bp:bp required_bp:bp|share:integer:merino_share_bp,"
    "required:integer:required_bp|-|merino_held merino_low share >= required|margin_bp=share - "
    "required;share_pct=v.quantize(Decimal(share) / 100, '0.01')|Merino share of the blend "
    "against the odour-control requirement..",
    "thermal-wicking-rate|wicking_height_cm minutes:i|height:positive:wicking_height_cm,"
    "minutes:positive_int:minutes|rate=height / minutes|wicking_fast wicking_slow rate >= "
    "Decimal('0.5')|cm_per_minute=v.quantize(rate, '0.001')|Capillary wicking height per "
    "minute in the strip test..",
    "thermal-drying-time|drying_minutes:i required_minutes:i|"
    "drying:positive_int:drying_minutes,required:positive_int:required_minutes|-|dries_fast "
    "dries_slow drying <= required|margin_minutes=required - drying|Drying time after "
    "saturation against the requirement..",
    "thermal-odour-retention|odour_grade:i required_grade:i wears:i|"
    "grade:nonnegative_int:odour_grade,required:positive_int:required_grade,"
    "wears:positive_int:wears|-|odour_held odour_retained grade >= required|margin=grade - "
    "required;wears=wears|Odour grade after repeated wears against the requirement..",
    "thermal-layer-share|layer_weight_g total_outfit_g|layer:positive:layer_weight_g,"
    "total:positive:total_outfit_g|share=pct(layer, total)|layer_light layer_heavy share <= 15|"
    "share_pct=share|Base layer share of total outfit weight..",
    "cap-size-fit|head_circumference_cm cap_circumference_cm|"
    "head:positive:head_circumference_cm,cap:positive:cap_circumference_cm|ease=cap - head|"
    "cap_fits cap_off_size Decimal(0) <= ease <= 2|ease_cm=v.quantize(ease, '0.1')|Cap "
    "circumference ease over head measurement..",
    "scarf-wrap-length|scarf_length_cm neck_circumference_cm wraps:i|"
    "scarf:positive:scarf_length_cm,neck:positive:neck_circumference_cm,"
    "wraps:positive_int:wraps|tail=(scarf - neck * wraps) / 2|scarf_tails_long "
    "scarf_tails_short tail >= 20|tail_cm=v.quantize(tail, '0.1')|Scarf tails remaining after "
    "the stated neck wraps..",
    "belt-hole-position|belt_length_cm waist_cm hole_spacing_cm|belt:positive:belt_length_cm,"
    "waist:positive:waist_cm,spacing:positive:hole_spacing_cm|overhang=belt - waist|belt_fits "
    "belt_short overhang >= 10|overhang_cm=v.quantize(overhang, '0.1');"
    "holes_beyond_waist=int(overhang / spacing)|Belt hole index for the waist measurement..",
    "tote-load-density|bag_volume_litres load_kg|volume:positive:bag_volume_litres,"
    "load:positive:load_kg|density=load / volume|carry_heavy carry_standard load > 8|"
    "kg_per_litre=v.quantize(density, '0.001')|Tote load density against comfortable carry..",
    "crossbody-strap-drop|strap_length_cm torso_cm|strap:positive:strap_length_cm,"
    "torso:positive:torso_cm|drop=strap / 2|drop_hip drop_waist drop >= torso|"
    "drop_cm=v.quantize(drop, '0.1')|Crossbody strap drop below the shoulder point..",
    "sock-cuff-grip|sock_cuff_cm ankle_cm|cuff:positive:sock_cuff_cm,ankle:positive:ankle_cm|-|"
    "sock_stays sock_slips cuff <= ankle|margin_cm=v.quantize(ankle - cuff, '0.1')|Sock cuff "
    "circumference against ankle for stay-up grip..",
    "fishing-vest-pockets|vest_pockets:i tackle_items:i|pockets:positive_int:vest_pockets,"
    "items:positive_int:tackle_items|-|pockets_ample pockets_short pockets >= items|"
    "items_per_pocket=v.quantize(Decimal(items) / pockets, '0.01')|Fishing vest pocket "
    "provision against tackle items..",
    "fishing-wading-grip|boot_sole_lugs:i lug_depth_mm|lugs:positive_int:boot_sole_lugs,"
    "depth:positive:lug_depth_mm|-|grip_held grip_slips lugs >= 20 and depth >= 5|"
    "total_lug_mm=v.quantize(depth * lugs, '0.1')|Wading boot lug count and depth for river "
    "grip..",
    "fishing-thermal-layer|thermal_layer_gsm:i water_temp_c|gsm:positive_int:thermal_layer_gsm,"
    "temp:decimal:water_temp_c|-|thermal_held thermal_cold gsm >= 200 or temp >= 15|gsm=gsm;"
    "water_temp_c=v.quantize(temp, '0.1')|Thermal layer weight against water temperature "
    "class..",
    "climbing-harness-fit|harness_waist_cm waist_cm|harness:positive:harness_waist_cm,"
    "waist:positive:waist_cm|ease=harness - waist|harness_fits harness_off Decimal(0) <= ease "
    "<= 10|ease_cm=v.quantize(ease, '0.1')|Harness waist belt ease over waist measurement..",
    "climbing-rope-device|rope_diameter_mm device_min_mm device_max_mm|"
    "rope:positive:rope_diameter_mm,low:positive:device_min_mm,high:positive:device_max_mm|-|"
    "rope_compatible rope_incompatible low <= rope <= high|margin_low_mm=v.quantize(rope - low,"
    " '0.01');margin_high_mm=v.quantize(high - rope, '0.01')|Rope diameter within the belay "
    "device range..",
    "climbing-helmet-fit|helmet_circumference_cm head_circumference_cm|"
    "helmet:positive:helmet_circumference_cm,head:positive:head_circumference_cm|ease=helmet - "
    "head|helmet_fits helmet_off Decimal(0) <= ease <= 3|ease_cm=v.quantize(ease, '0.1')|"
    "Climbing helmet circumference ease over the head..",
    "surfing-wetsuit-thickness|wetsuit_thickness_mm water_temp_c|"
    "thickness:positive:wetsuit_thickness_mm,temp:decimal:water_temp_c|-|wetsuit_warm "
    "wetsuit_cold thickness >= 4 or temp >= 18|mm_per_degree=v.quantize(thickness / max(temp, "
    "Decimal(1)), '0.001')|Wetsuit thickness against water temperature class..",
    "surfing-board-volume|board_volume_litres surfer_weight_kg|"
    "volume:positive:board_volume_litres,weight:positive:surfer_weight_kg|ratio=volume / "
    "weight|board_buoyant board_sink ratio >= Decimal('0.4')|litres_per_kg=v.quantize(ratio, "
    "'0.001')|Board volume per kilogram of surfer weight..",
    "surfing-wax-grade|wax_tropical_bp:bp water_temp_c|share:integer:wax_tropical_bp,"
    "temp:decimal:water_temp_c|-|wax_matched wax_mismatched (share >= 5000) == (temp >= 24)|"
    "tropical_pct=v.quantize(Decimal(share) / 100, '0.01')|Wax grade tropical share against "
    "water temperature..",
    "surfing-hood-thickness|hood_thickness_mm water_temp_c|thickness:decimal:hood_thickness_mm,"
    "temp:decimal:water_temp_c|-|hood_warm hood_cold thickness >= 3 or temp >= 14|"
    "thickness_mm=v.quantize(thickness, '0.1')|Wetsuit hood thickness against cold water "
    "class..",
    "sailing-thermal-layer|thermal_layer_gsm:i sea_temp_c|gsm:positive_int:thermal_layer_gsm,"
    "temp:decimal:sea_temp_c|-|thermal_held thermal_cold gsm >= 200 or temp >= 18|gsm=gsm|"
    "Thermal layer weight against sea temperature class..",
)

THERMAL_MATERIAL_CALCS: tuple[Calc, ...] = C.calcs
