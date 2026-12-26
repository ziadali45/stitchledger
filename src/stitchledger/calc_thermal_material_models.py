"""Thermal and sailing material arithmetic split from material models."""

from __future__ import annotations

from stitchledger.engine import Comparison, calcs_from, comparison_rows, model_rows

_THERMAL_MATERIAL_ROWS_1 = model_rows(
    "production",
    "surfing-fin-setup|fin_count:i board_type:t|fins:positive_int,board:text|"
    "expected=3 if board == 'thruster' else 4 if board == 'quad' else 1 if board == "
    "'single' else 3|fin_setup_matched fin_setup_off fins == expected|"
    "expected_fins=expected|Fin count against board type setup.",
    "thermal-seam-comfort|seam_count:i flatlock_share_bp:bp|seams:positive_int,"
    "share:integer|-|seams_flat seams_raised share >= 8000|flatlock_seams=seams * "
    "share // 10000;share_pct~0.01=Decimal(share) / 100|Flatlock share of seams "
    "against skin-contact comfort.",
)


_THERMAL_MATERIAL_ROWS_2 = comparison_rows(
    "production",
    Comparison(
        name="thermal-cuff-length",
        params="cuff_length_cm wrist_cm",
        held="cuff_covers",
        low="cuff_short",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Thumbhole cuff length beyond the wrist measurement.",
    ),
    Comparison(
        name="glove-length-fit",
        params="glove_length_cm hand_length_cm",
        held="glove_fits",
        low="glove_short",
        test="a>=b",
        field="ease_cm~0.1=a - b",
        summary="Glove length ease over hand length.",
    ),
    Comparison(
        name="fishing-fly-box-pocket",
        params="jacket_pocket_depth_cm fly_box_cm",
        held="box_fits",
        low="box_protrudes",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Jacket pocket depth against fly box size.",
    ),
    Comparison(
        name="surfing-leash-length",
        params="leash_length_m board_length_m",
        held="leash_matched",
        low="leash_short",
        test="a>=b",
        field="margin_m~0.01=a - b",
        summary="Leash length against board length.",
    ),
    Comparison(
        name="sailing-lifejacket-buoyancy",
        params="lifejacket_buoyancy_n required_n",
        held="buoyancy_held",
        low="buoyancy_low",
        test="a>=b",
        field="margin_n~0.1=a - b",
        summary="Lifejacket buoyancy against offshore requirement.",
    ),
    Comparison(
        name="sailing-rope-glove",
        params="glove_grip_cn rope_tension_cn",
        held="rope_held",
        low="rope_slips",
        test="a>=b",
        field="margin_cn~0.1=a - b",
        summary="Sailing glove grip against rope tension.",
    ),
    Comparison(
        name="sailing-dry-bag",
        params="dry_bag_volume_litres gear_volume_litres",
        held="gear_fits",
        low="gear_overflows",
        test="a>=b",
        field="margin_litres~0.1=a - b",
        summary="Dry bag volume against gear volume.",
    ),
    Comparison(
        name="sailing-hat-retainer",
        params="hat_retainer_cm head_circumference_cm",
        held="hat_retained",
        low="hat_lost",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Hat retainer cord length against head circumference.",
    ),
    Comparison(
        name="fishing-sun-protection",
        params="sun_protection_bp:bp required_bp:bp",
        held="sun_held",
        low="sun_exposed",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Sun protection share against the exposure requirement.",
    ),
    Comparison(
        name="climbing-trouser-stretch",
        params="trouser_stretch_bp:bp required_bp:bp",
        held="step_free",
        low="step_restricted",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Climbing trouser stretch against high-step requirement.",
    ),
    Comparison(
        name="hat-brim-shade",
        params="brim_width_cm face_width_cm",
        held="brim_shades",
        low="brim_narrow",
        test="a>=b/2",
        field="brim_ratio~0.001=a / b",
        summary="Hat brim width against face width for shade coverage.",
    ),
    Comparison(
        name="fishing-wader-height",
        params="wader_height_cm water_depth_cm",
        held="wader_dry",
        low="wader_floods",
        test="a>b",
        field="clearance_cm~0.1=a - b",
        summary="Wader height clearance above wading depth.",
    ),
    Comparison(
        name="fishing-rain-shell",
        params="rain_jacket_head_mm:i required_mm:i",
        held="shell_held",
        low="shell_leaks",
        test="a>=b",
        field="margin_mm=a - b",
        summary="Rain shell hydrostatic head against the requirement.",
    ),
    Comparison(
        name="fishing-glove-dexterity",
        params="glove_finger_openings:i dexterity_required:i",
        reads="nonnegative_int+dec positive_int+dec",
        held="dexterity_held",
        low="dexterity_limited",
        test="a>=b",
        field="margin=a - b",
        summary="Fingerless glove openings against dexterity need.",
    ),
    Comparison(
        name="climbing-shoe-downturn",
        params="shoe_downturn_mm required_mm",
        reads="decimal positive",
        held="downturn_aggressive",
        low="downturn_flat",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Climbing shoe downturn against route requirement.",
    ),
    Comparison(
        name="climbing-chalk-bag",
        params="chalk_bag_volume_ml chalk_g",
        held="chalk_ample",
        low="chalk_tight",
        test="a>=b*4",
        field="ml_per_gram~0.01=a / b",
        summary="Chalk bag volume against chalk carried.",
    ),
    Comparison(
        name="climbing-quickdraw-count",
        params="quickdraw_count:i route_bolts:i",
        held="draws_ample",
        low="draws_short",
        test="a>=b+2",
        field="margin=a - b",
        summary="Quickdraws carried against route bolt count.",
    ),
    Comparison(
        name="climbing-approach-grip",
        params="approach_shoe_grip required_grip",
        reads="decimal positive",
        held="grip_held",
        low="grip_slips",
        test="a>=b",
        field="margin~0.001=a - b",
        summary="Approach shoe grip coefficient against scramble requirement.",
    ),
    Comparison(
        name="surfing-rashguard-upf",
        params="rashguard_upf:i required_upf:i",
        held="upf_held",
        low="upf_low",
        test="a>=b",
        field="margin=a - b",
        summary="Rashguard UPF rating against sun requirement.",
    ),
    Comparison(
        name="surfing-reef-booties",
        params="bootie_thickness_mm reef_sharpness:i",
        held="booties_held",
        low="booties_cut",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Reef bootie sole thickness against reef sharpness.",
    ),
    Comparison(
        name="sailing-foul-weather",
        params="foul_weather_head_mm:i required_mm:i",
        held="foulies_held",
        low="foulies_leak",
        test="a>=b",
        field="margin_mm=a - b",
        summary="Foul weather gear hydrostatic head against requirement.",
    ),
    Comparison(
        name="sailing-deck-shoe-grip",
        params="deck_shoe_grip required_grip",
        reads="decimal positive",
        held="grip_held",
        low="grip_slips",
        test="a>=b",
        field="margin~0.001=a - b",
        summary="Deck shoe wet grip coefficient against requirement.",
    ),
    Comparison(
        name="sailing-salopette-height",
        params="salopette_height_cm torso_cm",
        held="bib_high",
        low="bib_low",
        test="a>=b/2",
        field="bib_share_pct=pct(a, b)",
        summary="Salopette bib height share of torso.",
    ),
    "thermal-tog-per-weight|fabric_gsm:i tog_rating|gsm:positive_int,tog:decimal|-|"
    "thermal_efficient thermal_heavy tog * 100 >= gsm|tog_per_100gsm~0.01=tog * 100 / "
    "gsm|Insulation tog per fabric weight for base-layer comparison..",
    "thermal-merino-share|merino_share_bp:bp required_bp:bp|share:integer,"
    "required:integer|-|merino_held merino_low share >= required|margin_bp=share - "
    "required;share_pct~0.01=Decimal(share) / 100|Merino share of the blend against "
    "the odour-control requirement..",
    "thermal-wicking-rate|wicking_height_cm minutes:i|height:positive,"
    "minutes:positive_int|rate=height / minutes|wicking_fast wicking_slow rate >= "
    "Decimal('0.5')|cm_per_minute~0.001=rate|Capillary wicking height per minute in "
    "the strip test..",
    "thermal-drying-time|drying_minutes:i required_minutes:i|drying:positive_int,"
    "required:positive_int|-|dries_fast dries_slow drying <= required|"
    "margin_minutes=required - drying|Drying time after saturation against the "
    "requirement..",
    "thermal-odour-retention|odour_grade:i required_grade:i wears:i|"
    "grade:nonnegative_int,required:positive_int,wears:positive_int|-|odour_held "
    "odour_retained grade >= required|margin=grade - required;wears|Odour grade after "
    "repeated wears against the requirement..",
    "thermal-layer-share|layer_weight_g total_outfit_g|layer:positive,total:positive|"
    "share=pct(layer, total)|layer_light layer_heavy share <= 15|share_pct=share|Base "
    "layer share of total outfit weight..",
    "cap-size-fit|head_circumference_cm cap_circumference_cm|head:positive,"
    "cap:positive|ease=cap - head|cap_fits cap_off_size Decimal(0) <= ease <= 2|"
    "ease_cm~0.1=ease|Cap circumference ease over head measurement..",
    "scarf-wrap-length|scarf_length_cm neck_circumference_cm wraps:i|scarf:positive,"
    "neck:positive,wraps:positive_int|tail=(scarf - neck * wraps) / 2|scarf_tails_long "
    "scarf_tails_short tail >= 20|tail_cm~0.1=tail|Scarf tails remaining after the "
    "stated neck wraps..",
    "belt-hole-position|belt_length_cm waist_cm hole_spacing_cm|belt:positive,"
    "waist:positive,spacing:positive|overhang=belt - waist|belt_fits belt_short "
    "overhang >= 10|overhang_cm~0.1=overhang;holes_beyond_waist=int(overhang / "
    "spacing)|Belt hole index for the waist measurement..",
    "tote-load-density|bag_volume_litres load_kg|volume:positive,load:positive|"
    "density=load / volume|carry_heavy carry_standard load > 8|"
    "kg_per_litre~0.001=density|Tote load density against comfortable carry..",
    "crossbody-strap-drop|strap_length_cm torso_cm|strap:positive,torso:positive|"
    "drop=strap / 2|drop_hip drop_waist drop >= torso|drop_cm~0.1=drop|Crossbody strap "
    "drop below the shoulder point..",
    "sock-cuff-grip|sock_cuff_cm ankle_cm|cuff:positive,ankle:positive|-|sock_stays "
    "sock_slips cuff <= ankle|margin_cm~0.1=ankle - cuff|Sock cuff circumference "
    "against ankle for stay-up grip..",
    "fishing-vest-pockets|vest_pockets:i tackle_items:i|pockets:positive_int,"
    "items:positive_int|-|pockets_ample pockets_short pockets >= items|"
    "items_per_pocket~0.01=Decimal(items) / pockets|Fishing vest pocket provision "
    "against tackle items..",
    "fishing-wading-grip|boot_sole_lugs:i lug_depth_mm|lugs:positive_int,"
    "depth:positive|-|grip_held grip_slips lugs >= 20 and depth >= 5|"
    "total_lug_mm~0.1=depth * lugs|Wading boot lug count and depth for river grip..",
    "fishing-thermal-layer|thermal_layer_gsm:i water_temp_c|gsm:positive_int,"
    "temp:decimal|-|thermal_held thermal_cold gsm >= 200 or temp >= 15|gsm;"
    "water_temp_c~0.1=temp|Thermal layer weight against water temperature class..",
    "climbing-harness-fit|harness_waist_cm waist_cm|harness:positive,waist:positive|"
    "ease=harness - waist|harness_fits harness_off Decimal(0) <= ease <= 10|"
    "ease_cm~0.1=ease|Harness waist belt ease over waist measurement..",
    "climbing-rope-device|rope_diameter_mm device_min_mm device_max_mm|rope:positive,"
    "low:positive,high:positive|-|rope_compatible rope_incompatible low <= rope <= "
    "high|margin_low_mm~0.01=rope - low;margin_high_mm~0.01=high - rope|Rope diameter "
    "within the belay device range..",
    "climbing-helmet-fit|helmet_circumference_cm head_circumference_cm|helmet:positive,"
    "head:positive|ease=helmet - head|helmet_fits helmet_off Decimal(0) <= ease <= 3|"
    "ease_cm~0.1=ease|Climbing helmet circumference ease over the head..",
    "surfing-wetsuit-thickness|wetsuit_thickness_mm water_temp_c|thickness:positive,"
    "temp:decimal|-|wetsuit_warm wetsuit_cold thickness >= 4 or temp >= 18|"
    "mm_per_degree~0.001=thickness / max(temp, Decimal(1))|Wetsuit thickness against "
    "water temperature class..",
    "surfing-board-volume|board_volume_litres surfer_weight_kg|volume:positive,"
    "weight:positive|ratio=volume / weight|board_buoyant board_sink ratio >= "
    "Decimal('0.4')|litres_per_kg~0.001=ratio|Board volume per kilogram of surfer "
    "weight..",
    "surfing-wax-grade|wax_tropical_bp:bp water_temp_c|share:integer,temp:decimal|-|"
    "wax_matched wax_mismatched (share >= 5000) == (temp >= 24)|"
    "tropical_pct~0.01=Decimal(share) / 100|Wax grade tropical share against water "
    "temperature..",
    "surfing-hood-thickness|hood_thickness_mm water_temp_c|thickness:decimal,"
    "temp:decimal|-|hood_warm hood_cold thickness >= 3 or temp >= 14|"
    "thickness_mm~0.1=thickness|Wetsuit hood thickness against cold water class..",
    "sailing-thermal-layer|thermal_layer_gsm:i sea_temp_c|gsm:positive_int,"
    "temp:decimal|-|thermal_held thermal_cold gsm >= 200 or temp >= 18|gsm|Thermal "
    "layer weight against sea temperature class..",
)

THERMAL_MATERIAL_CALCS = calcs_from(__name__) + _THERMAL_MATERIAL_ROWS_1 + _THERMAL_MATERIAL_ROWS_2
