"""Uniform and occasion people arithmetic split from people models."""

from __future__ import annotations

from stitchledger.engine import Comparison, calcs_from, comparison_rows

_UNIFORM_PEOPLE_ROWS_1 = comparison_rows("production",
    "scrubs-colour-coding|colour_code:t departments:t|"
    "code:text:colour_code,coded:text_list:departments|-|"
    "colour_coded colour_uncoded code in coded|departments_coded=len(coded)|"
    "Department colour code present in the stated coding list.",
    Comparison(name="chef-hat-height",
        params="hat_height_cm required_height_cm", held="hat_standard",
        low="hat_short", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Chef hat height against the house standard."),
    Comparison(name="chef-apron-coverage",
        params="apron_length_cm knee_height_cm", held="apron_covers",
        low="apron_short", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Apron length against knee height for splash coverage."),
    Comparison(name="school-skirt-length", params="skirt_length_cm knee_height_cm",
        held="skirt_compliant", low="skirt_short",
        test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Skirt length against the school knee rule."),
    Comparison(name="equestrian-boot-height", params="boot_height_cm calf_cm",
        held="boot_tall", low="boot_short", test="a>=b", field="margin_cm=v.quantize(a - b, '0.1')",
        summary="Riding boot height against calf measurement."),
    Comparison(name="equestrian-rein-grip", params="glove_grip_cn rein_tension_cn",
        held="rein_held", low="rein_slips", test="a>=b", field="margin_cn=v.quantize(a - b, '0.1')",
        summary="Glove grip force against rein tension."),
    Comparison(name="tennis-sweatband-capacity",
        params="sweatband_absorbency_ml sweat_ml", held="sweatband_holds",
        low="sweatband_saturated", test="a>=b", field="margin_ml=v.quantize(a - b, '0.1')",
        summary="Sweatband absorbency against match sweat volume."),
    Comparison(name="tennis-shoe-lateral",
        params="shoe_lateral_support_n required_n", held="lateral_held",
        low="lateral_rolls", test="a>=b", field="margin_n=v.quantize(a - b, '0.1')",
        summary="Court shoe lateral support against change-of-direction load."),
    Comparison(name="winter-hand-warmer", params="hand_warmer_hours required_hours",
        held="warmer_held",
        low="warmer_fades", test="a>=b", field="margin_hours=v.quantize(a - b, '0.1')",
        summary="Hand warmer duration against outing requirement."),
    Comparison(name="equestrian-seat-grip",
        params="seat_grip_bp:bp required_bp:bp", held="seat_secure", low="seat_slips", test="a>=b",
        field="margin_bp=a - b", summary="Full-seat grip share against the stability requirement."),
    Comparison(name="tennis-dress-stretch", params="dress_stretch_bp:bp required_bp:bp",
        held="stretch_held", low="stretch_restricts", test="a>=b", field="margin_bp=a - b",
        summary="Tennis dress stretch against serve movement requirement."),
    Comparison(name="winter-hat-coverage", params="hat_coverage_bp:bp required_bp:bp",
        held="ears_covered", low="ears_exposed", test="a>=b",
        field="margin_bp=a - b", summary="Hat ear coverage share against cold requirement."),
    Comparison(name="tennis-skirt-length", params="skirt_length_cm thigh_cm", held="skirt_match",
        low="skirt_short", test="a>=b*0.8",
        field="skirt_share_pct=pct(a, b)", summary="Tennis skirt length proportion of thigh."),
    Comparison(name="winter-coat-length", params="coat_length_cm torso_cm",
        held="coat_long", low="coat_short", test="a>=b*1.5", field="coat_share_pct=pct(a, b)",
        summary="Winter coat length share of torso for coverage class."),
    Comparison(name="scrubs-pocket-provision",
        params="pocket_count:i required_pockets:i", reads="nonnegative_int+dec positive_int+dec",
        held="pockets_covered", low="pockets_short", test="a>=b",
        field="margin=a - b", summary="Pocket provision against the clinical role requirement."),
    Comparison(name="kitchen-shoe-grip",
        params="shoe_grip_coefficient required_coefficient", reads="decimal positive",
        held="grip_held", low="grip_slips", test="a>=b", field="margin=v.quantize(a - b, '0.001')",
        summary="Kitchen shoe grip coefficient against the slip requirement."),
    Comparison(name="school-tie-length", params="tie_length_cm pupil_height_cm",
        held="tie_proportioned", low="tie_long", test="a<=b/3",
        field="tie_share_pct=pct(a, b)", summary="Tie length proportion of pupil height."),
    Comparison(name="equestrian-knee-patch", params="knee_patch_cm thigh_cm",
        held="patch_full", low="patch_partial", test="a>=b/2", field="patch_share_pct=pct(a, b)",
        summary="Knee patch coverage of the thigh for saddle grip."),
    Comparison(name="equestrian-show-jacket",
        params="jacket_length_cm torso_cm", held="jacket_classic", low="jacket_short", test="a>=b",
        field="jacket_share_pct=pct(a, b)", summary="Show jacket length share of torso."),
    Comparison(name="equestrian-stock-tie",
        params="stock_tie_length_cm neck_cm", held="stock_wraps",
        low="stock_short", test="a>=b*2", field="wraps=v.quantize(a / b, '0.01')",
        summary="Stock tie length against neck circumference wraps."),
    Comparison(name="tennis-ball-pocket",
        params="ball_pocket_count:i balls:i", held="balls_carried", low="balls_short",
        test="a>=b", field="margin=a - b", summary="Ball pocket provision against balls carried."),
    Comparison(name="tennis-visor-shade", params="visor_brim_cm face_width_cm", held="visor_shades",
        low="visor_narrow", test="a>=b/2", field="brim_ratio=v.quantize(a / b, '0.001')",
        summary="Visor brim shade proportion of face width."),
    Comparison(name="tennis-shorts-inseam",
        params="shorts_inseam_cm thigh_cm", held="inseam_match", low="inseam_short", test="a>=b/2",
        field="inseam_share_pct=pct(a, b)", summary="Tennis shorts inseam proportion of thigh."),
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

UNIFORM_PEOPLE_CALCS = calcs_from(__name__) + _UNIFORM_PEOPLE_ROWS_1
