"""Thermal and sailing material arithmetic split from material models."""

from __future__ import annotations

from stitchledger.engine import Comparison, calcs_from, comparison_rows, model_rows

_THERMAL_MATERIAL_ROWS_1 = model_rows("production",
    "surfing-fin-setup|fin_count:i board_type:t|"
    "fins:positive_int:fin_count,board:text:board_type|"
    "expected=3 if board == 'thruster' else 4 if board == 'quad'"
    " else 1 if board == 'single' else 3|"
    "fin_setup_matched fin_setup_off fins == expected|expected_fins=expected|"
    "Fin count against board type setup.",
    "thermal-seam-comfort|seam_count:i flatlock_share_bp:bp|"
    "seams:positive_int:seam_count,share:integer:flatlock_share_bp|-|"
    "seams_flat seams_raised share >= 8000|flatlock_seams=seams * share // 10000;"
    "share_pct=v.quantize(Decimal(share) / 100, '0.01')|"
    "Flatlock share of seams against skin-contact comfort.",
)


_THERMAL_MATERIAL_ROWS_2 = comparison_rows("production",
    Comparison(name="thermal-cuff-length", params="cuff_length_cm wrist_cm", held="cuff_covers",
        low="cuff_short", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Thumbhole cuff length beyond the wrist measurement."),
    Comparison(name="glove-length-fit", params="glove_length_cm hand_length_cm", held="glove_fits",
        low="glove_short", test="a>=b", field="ease_cm=v.quantize(a - b, '0.1')",
        summary="Glove length ease over hand length."),
    Comparison(name="fishing-fly-box-pocket",
        params="jacket_pocket_depth_cm fly_box_cm", held="box_fits",
        low="box_protrudes", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Jacket pocket depth against fly box size."),
    Comparison(name="surfing-leash-length", params="leash_length_m board_length_m",
        held="leash_matched", low="leash_short", test="a>=b",
        field="margin_m=v.quantize(a - b, '0.01')", summary="Leash length against board length."),
    Comparison(name="sailing-lifejacket-buoyancy", params="lifejacket_buoyancy_n required_n",
        held="buoyancy_held", low="buoyancy_low", test="a>=b",
        field="margin_n=v.quantize(a - b, '0.1')",
        summary="Lifejacket buoyancy against offshore requirement."),
    Comparison(name="sailing-rope-glove", params="glove_grip_cn rope_tension_cn",
        held="rope_held", low="rope_slips", test="a>=b", field="margin_cn=v.quantize(a - b, '0.1')",
        summary="Sailing glove grip against rope tension."),
    Comparison(name="sailing-dry-bag",
        params="dry_bag_volume_litres gear_volume_litres", held="gear_fits",
        low="gear_overflows", test="a>=b", field="margin_litres=v.quantize(a - b, '0.1')",
        summary="Dry bag volume against gear volume."),
    Comparison(name="sailing-hat-retainer",
        params="hat_retainer_cm head_circumference_cm", held="hat_retained",
        low="hat_lost", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Hat retainer cord length against head circumference."),
    Comparison(name="fishing-sun-protection", params="sun_protection_bp:bp required_bp:bp",
        held="sun_held", low="sun_exposed", test="a>=b",
        field="margin_bp=a - b", summary="Sun protection share against the exposure requirement."),
    Comparison(name="climbing-trouser-stretch", params="trouser_stretch_bp:bp required_bp:bp",
        held="step_free", low="step_restricted", test="a>=b",
        field="margin_bp=a - b", summary="Climbing trouser stretch against high-step requirement."),
    Comparison(name="hat-brim-shade", params="brim_width_cm face_width_cm", held="brim_shades",
        low="brim_narrow", test="a>=b/2", field="brim_ratio=v.quantize(a / b, '0.001')",
        summary="Hat brim width against face width for shade coverage."),
    Comparison(name="fishing-wader-height",
        params="wader_height_cm water_depth_cm", held="wader_dry", low="wader_floods", test="a>b",
        field="clearance_cm=v.quantize(a - b, '0.1')",
        summary="Wader height clearance above wading depth."),
    Comparison(name="fishing-rain-shell", params="rain_jacket_head_mm:i required_mm:i",
        held="shell_held", low="shell_leaks", test="a>=b",
        field="margin_mm=a - b", summary="Rain shell hydrostatic head against the requirement."),
    Comparison(name="fishing-glove-dexterity",
        params="glove_finger_openings:i dexterity_required:i",
        reads="nonnegative_int+dec positive_int+dec",
        held="dexterity_held", low="dexterity_limited", test="a>=b",
        field="margin=a - b", summary="Fingerless glove openings against dexterity need."),
    Comparison(name="climbing-shoe-downturn",
        params="shoe_downturn_mm required_mm", reads="decimal positive", held="downturn_aggressive",
        low="downturn_flat", test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Climbing shoe downturn against route requirement."),
    Comparison(name="climbing-chalk-bag", params="chalk_bag_volume_ml chalk_g", held="chalk_ample",
        low="chalk_tight", test="a>=b*4", field="ml_per_gram=v.quantize(a / b, '0.01')",
        summary="Chalk bag volume against chalk carried."),
    Comparison(name="climbing-quickdraw-count", params="quickdraw_count:i route_bolts:i",
        held="draws_ample", low="draws_short", test="a>=b+2",
        field="margin=a - b", summary="Quickdraws carried against route bolt count."),
    Comparison(name="climbing-approach-grip", params="approach_shoe_grip required_grip",
        reads="decimal positive", held="grip_held", low="grip_slips", test="a>=b",
        field="margin=v.quantize(a - b, '0.001')",
        summary="Approach shoe grip coefficient against scramble requirement."),
    Comparison(name="surfing-rashguard-upf",
        params="rashguard_upf:i required_upf:i", held="upf_held", low="upf_low",
        test="a>=b", field="margin=a - b", summary="Rashguard UPF rating against sun requirement."),
    Comparison(name="surfing-reef-booties", params="bootie_thickness_mm reef_sharpness:i",
        held="booties_held",
        low="booties_cut", test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Reef bootie sole thickness against reef sharpness."),
    Comparison(name="sailing-foul-weather", params="foul_weather_head_mm:i required_mm:i",
        held="foulies_held", low="foulies_leak", test="a>=b",
        field="margin_mm=a - b", summary="Foul weather gear hydrostatic head against requirement."),
    Comparison(name="sailing-deck-shoe-grip",
        params="deck_shoe_grip required_grip", reads="decimal positive",
        held="grip_held", low="grip_slips", test="a>=b", field="margin=v.quantize(a - b, '0.001')",
        summary="Deck shoe wet grip coefficient against requirement."),
    Comparison(name="sailing-salopette-height",
        params="salopette_height_cm torso_cm", held="bib_high", low="bib_low", test="a>=b/2",
        field="bib_share_pct=pct(a, b)", summary="Salopette bib height share of torso."),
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
    "required;wears|Odour grade after repeated wears against the requirement..",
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
    "temp:decimal:water_temp_c|-|thermal_held thermal_cold gsm >= 200 or temp >= 15|gsm;"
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
    "temp:decimal:sea_temp_c|-|thermal_held thermal_cold gsm >= 200 or temp >= 18|gsm|Thermal "
    "layer weight against sea temperature class..",
)

THERMAL_MATERIAL_CALCS = (
    calcs_from(__name__) + _THERMAL_MATERIAL_ROWS_1 +
    _THERMAL_MATERIAL_ROWS_2
)
