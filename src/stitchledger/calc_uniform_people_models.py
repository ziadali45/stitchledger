"""Uniform and occasion people arithmetic split from people models."""

from __future__ import annotations

from stitchledger.engine import CalcResult, Values, calcs_from, model_rows
from stitchledger.engine import production as C


@C("colour_code:t departments:t")
def scrubs_colour_coding(values: Values) -> CalcResult:
    """Department colour code present in the stated coding list."""
    code = str(values["colour_code"])
    departments = str(values["departments"])
    coded = [part.strip() for part in departments.split(",") if part.strip()]
    return "colour_coded" if code in coded else "colour_uncoded", {"departments_coded": len(coded)}


_UNIFORM_PEOPLE_MODELS_MODELS_1 = model_rows("production",
    "chef-hat-height|hat_height_cm required_height_cm|a:positive:hat_height_cm,"
    "b:positive:required_height_cm|-|hat_standard hat_short a>=b|margin_cm=v.quantize(a - b, "
    "'0.1')|Chef hat height against the house standard.",
    "chef-apron-coverage|apron_length_cm knee_height_cm|a:positive:apron_length_cm,"
    "b:positive:knee_height_cm|-|apron_covers apron_short a>=b|margin_cm=v.quantize(a - b, "
    "'0.1')|Apron length against knee height for splash coverage.",
    "school-skirt-length|skirt_length_cm knee_height_cm|a:positive:skirt_length_cm,"
    "b:positive:knee_height_cm|-|skirt_compliant skirt_short a>=b|margin_cm=v.quantize(a - b, "
    "'0.1')|Skirt length against the school knee rule.",
    "equestrian-boot-height|boot_height_cm calf_cm|a:positive:boot_height_cm,"
    "b:positive:calf_cm|-|boot_tall boot_short a>=b|margin_cm=v.quantize(a - b, '0.1')|Riding "
    "boot height against calf measurement.",
    "equestrian-rein-grip|glove_grip_cn rein_tension_cn|a:positive:glove_grip_cn,"
    "b:positive:rein_tension_cn|-|rein_held rein_slips a>=b|margin_cn=v.quantize(a - b, '0.1')|"
    "Glove grip force against rein tension.",
    "tennis-sweatband-capacity|sweatband_absorbency_ml sweat_ml|"
    "a:positive:sweatband_absorbency_ml,b:positive:sweat_ml|-|sweatband_holds "
    "sweatband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|Sweatband absorbency against "
    "match sweat volume.",
    "tennis-shoe-lateral|shoe_lateral_support_n required_n|a:positive:shoe_lateral_support_n,"
    "b:positive:required_n|-|lateral_held lateral_rolls a>=b|margin_n=v.quantize(a - b, '0.1')|"
    "Court shoe lateral support against change-of-direction load.",
    "winter-hand-warmer|hand_warmer_hours required_hours|a:positive:hand_warmer_hours,"
    "b:positive:required_hours|-|warmer_held warmer_fades a>=b|margin_hours=v.quantize(a - b, "
    "'0.1')|Hand warmer duration against outing requirement.",
    "equestrian-seat-grip|seat_grip_bp:bp required_bp:bp|a:integer+dec:seat_grip_bp,"
    "b:integer+dec:required_bp|-|seat_secure seat_slips a>=b|margin_bp=a - b|Full-seat grip "
    "share against the stability requirement.",
    "tennis-dress-stretch|dress_stretch_bp:bp required_bp:bp|a:integer+dec:dress_stretch_bp,"
    "b:integer+dec:required_bp|-|stretch_held stretch_restricts a>=b|margin_bp=a - b|Tennis "
    "dress stretch against serve movement requirement.",
    "winter-hat-coverage|hat_coverage_bp:bp required_bp:bp|a:integer+dec:hat_coverage_bp,"
    "b:integer+dec:required_bp|-|ears_covered ears_exposed a>=b|margin_bp=a - b|Hat ear "
    "coverage share against cold requirement.",
    "tennis-skirt-length|skirt_length_cm thigh_cm|a:positive:skirt_length_cm,"
    "b:positive:thigh_cm|-|skirt_match skirt_short a>=b*0.8|skirt_share_pct=pct(a, b)|Tennis "
    "skirt length proportion of thigh.",
    "winter-coat-length|coat_length_cm torso_cm|a:positive:coat_length_cm,b:positive:torso_cm|"
    "-|coat_long coat_short a>=b*1.5|coat_share_pct=pct(a, b)|Winter coat length share of "
    "torso for coverage class.",
    "scrubs-pocket-provision|pocket_count:i required_pockets:i|"
    "a:nonnegative_int+dec:pocket_count,b:positive_int+dec:required_pockets|-|pockets_covered "
    "pockets_short a>=b|margin=a - b|Pocket provision against the clinical role requirement.",
    "kitchen-shoe-grip|shoe_grip_coefficient required_coefficient|"
    "a:decimal:shoe_grip_coefficient,b:positive:required_coefficient|-|grip_held grip_slips "
    "a>=b|margin=v.quantize(a - b, '0.001')|Kitchen shoe grip coefficient against the slip "
    "requirement.",
    "school-tie-length|tie_length_cm pupil_height_cm|a:positive:tie_length_cm,"
    "b:positive:pupil_height_cm|-|tie_proportioned tie_long a<=b/3|tie_share_pct=pct(a, b)|Tie "
    "length proportion of pupil height.",
    "equestrian-knee-patch|knee_patch_cm thigh_cm|a:positive:knee_patch_cm,b:positive:thigh_cm|"
    "-|patch_full patch_partial a>=b/2|patch_share_pct=pct(a, b)|Knee patch coverage of the "
    "thigh for saddle grip.",
    "equestrian-show-jacket|jacket_length_cm torso_cm|a:positive:jacket_length_cm,"
    "b:positive:torso_cm|-|jacket_classic jacket_short a>=b|jacket_share_pct=pct(a, b)|Show "
    "jacket length share of torso.",
    "equestrian-stock-tie|stock_tie_length_cm neck_cm|a:positive:stock_tie_length_cm,"
    "b:positive:neck_cm|-|stock_wraps stock_short a>=b*2|wraps=v.quantize(a / b, '0.01')|Stock "
    "tie length against neck circumference wraps.",
    "tennis-ball-pocket|ball_pocket_count:i balls:i|a:positive_int+dec:ball_pocket_count,"
    "b:positive_int+dec:balls|-|balls_carried balls_short a>=b|margin=a - b|Ball pocket "
    "provision against balls carried.",
    "tennis-visor-shade|visor_brim_cm face_width_cm|a:positive:visor_brim_cm,"
    "b:positive:face_width_cm|-|visor_shades visor_narrow a>=b/2|brim_ratio=v.quantize(a / b, "
    "'0.001')|Visor brim shade proportion of face width.",
    "tennis-shorts-inseam|shorts_inseam_cm thigh_cm|a:positive:shorts_inseam_cm,"
    "b:positive:thigh_cm|-|inseam_match inseam_short a>=b/2|inseam_share_pct=pct(a, b)|Tennis "
    "shorts inseam proportion of thigh.",
    "scrubs-hygiene-wash|wash_temp_c required_temp_c cycles:i|temp:decimal:wash_temp_c,"
    "required:positive:required_temp_c,cycles:positive_int:cycles|-|hygiene_held hygiene_short "
    "temp >= required|margin_c=v.quantize(temp - required, '0.1');cycles|Healthcare laundry "
    "temperature against the hygiene requirement..",
    "scrubs-fluid-resistance|fluid_ml strike_through_ml|fluid:positive:fluid_ml,"
    "through:decimal:strike_through_ml|-|fluid_blocked fluid_penetrates through == 0|"
    "penetration_pct=pct(through, fluid)|Fluid strike-through against the applied challenge "
    "volume..",
    "chef-jacket-ventilation|jacket_layers:i kitchen_temp_c|layers:positive_int:jacket_layers,"
    "temp:decimal:kitchen_temp_c|-|ventilation_needed ventilation_ok temp >= 30 and layers > 1|"
    "layers;kitchen_temp_c=v.quantize(temp, '0.1')|Jacket layering against kitchen working "
    "temperature..",
    "school-blazer-demand|pupils:i blazer_share_bp:bp|pupils:positive_int:pupils,"
    "share:integer:blazer_share_bp|blazers=ceil(Decimal(pupils) * share / 10000)|blazer_bulk "
    "blazer_standard blazers > 500|blazers|Blazer demand from pupil count and blazer-wearing "
    "share..",
    "school-growth-allowance|growth_cm term_months:i|growth:decimal:growth_cm,"
    "months:positive_int:term_months|-|growth_fast growth_steady growth / months >= 1|"
    "cm_per_month=v.quantize(growth / months, '0.01')|Growth allowance per term month for "
    "uniform sizing..",
    "school-pe-kit-rotation|pe_kit_sets:i pupils:i wash_days:i|sets:positive_int:pe_kit_sets,"
    "pupils:positive_int:pupils,wash:positive_int:wash_days|-|rotation_covered rotation_tight "
    "sets >= pupils * 2|sets_per_pupil=v.quantize(Decimal(sets) / pupils, '0.01');"
    "wash_days=wash|PE kit sets per pupil against the wash rotation..",
    "school-shoe-size-curve|shoe_size_step sizes:i pupils:i|step:positive:shoe_size_step,"
    "sizes:positive_int:sizes,pupils:positive_int:pupils|-|curve_wide curve_standard sizes >= "
    "8|range_sizes=v.quantize(step * (sizes - 1), '0.1');"
    "pupils_per_size=v.quantize(Decimal(pupils) / sizes, '0.1')|Shoe size range and average "
    "pupils per size..",
    "school-lost-property|lost_items:i pupils:i term_weeks:i|lost:nonnegative_int:lost_items,"
    "pupils:positive_int:pupils,weeks:positive_int:term_weeks|rate=Decimal(lost) / (pupils * "
    "weeks)|loss_high loss_standard rate > Decimal('0.05')|"
    "items_per_pupil_week=v.quantize(rate, '0.001')|Lost uniform items per pupil per term "
    "week..",
    "school-uniform-grant|grant_cents:m uniform_cost:m pupils:i|grant:integer:grant_cents,"
    "cost:integer:uniform_cost,pupils:positive_int:pupils|-|grant_covers grant_partial grant "
    ">= cost|shortfall_per_pupil_cents=cost - grant;total_shortfall_cents=(cost - grant) * "
    "pupils|Uniform grant coverage of the full uniform cost..",
    "equestrian-helmet-fit|helmet_circumference_cm head_circumference_cm|"
    "helmet:positive:helmet_circumference_cm,head:positive:head_circumference_cm|ease=helmet - "
    "head|helmet_fits helmet_off Decimal(0) <= ease <= 2|ease_cm=v.quantize(ease, '0.1')|"
    "Riding helmet circumference ease over the head..",
    "equestrian-breeches-rise|breeches_waist_cm waist_cm rise_cm|"
    "breeches:positive:breeches_waist_cm,waist:positive:waist_cm,rise:positive:rise_cm|-|"
    "rise_high rise_mid rise >= 28|waist_ease_cm=v.quantize(breeches - waist, '0.1')|Breeches "
    "waist ease and rise class..",
    "tennis-warmup-ratio|warmup_minutes:i match_minutes:i|warmup:positive_int:warmup_minutes,"
    "match:positive_int:match_minutes|-|warmup_ample warmup_brief warmup >= 15|"
    "warmup_share_pct=pct(Decimal(warmup), Decimal(match))|Warm-up minutes as a share of match "
    "duration..",
    "winter-glove-insulation|glove_insulation_gsm:i temperature_c:s|"
    "gsm:positive_int:glove_insulation_gsm,temp:decimal:temperature_c|-|gloves_warm "
    "gloves_cold gsm >= 100 or temp >= 0|gsm;temperature_c=v.quantize(temp, '0.1')|Glove "
    "insulation weight against temperature class..",
    "winter-scarf-wraps|scarf_length_cm neck_cm wraps:i|scarf:positive:scarf_length_cm,"
    "neck:positive:neck_cm,wraps:positive_int:wraps|tail=(scarf - neck * wraps) / 2|"
    "scarf_tails_long scarf_tails_short tail >= 25|tail_cm=v.quantize(tail, '0.1')|Scarf tails "
    "after neck wraps in winter styling..",
    "winter-boot-insulation|boot_insulation_gsm:i temperature_c:s|"
    "gsm:positive_int:boot_insulation_gsm,temp:decimal:temperature_c|-|boots_warm boots_cold "
    "gsm >= 200 or temp >= 0|gsm|Boot insulation weight against temperature class..",
    "winter-layer-count|thermal_layers:i temperature_c:s|layers:positive_int:thermal_layers,"
    "temp:decimal:temperature_c|needed=3 if temp < -10 else 2 if temp < 0 else 1|layers_held "
    "layers_short layers >= needed|needed_layers=needed;margin=layers - needed|Thermal layer "
    "count against temperature class..",
    "winter-coat-fill|coat_fill_grams garment_area_m2|fill:positive:coat_fill_grams,"
    "area:positive:garment_area_m2|density=fill / area|fill_warm fill_light density >= 100|"
    "grams_per_m2=v.quantize(density, '0.1')|Coat insulation fill weight per garment area..",
)

UNIFORM_PEOPLE_CALCS = calcs_from(__name__) + _UNIFORM_PEOPLE_MODELS_MODELS_1
