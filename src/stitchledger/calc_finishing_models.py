"""Finishing arithmetic: fusing, ironing, folding, polybag and hanger quantities,
with denim and bridal finishing families declared in the same home."""

from __future__ import annotations

from stitchledger.engine import Comparison, comparison_rows, model_rows

_FINISHING_ROWS_1 = model_rows(
    "production",
    "fusing-press-plan|pieces_per_cycle cycle_seconds temp_c pressure_bar "
    "dwell_seconds|pieces:positive_int,cycle:positive,temp:positive,pressure:positive,"
    "dwell:positive|verdict='temperature_outside_window' if not 140 <= temp <= 160 "
    "else 'pressure_outside_window' if not 2 <= pressure <= 4 else "
    "'dwell_outside_window' if not 10 <= dwell <= 20 else 'fusing_window'|=verdict|"
    "pieces_per_hour~=pieces * 3600 / cycle;pieces_per_shift~=pieces * 3600 * 8 / "
    "cycle;dwell_share_pct=pct(dwell, cycle) if dwell <= cycle else Decimal('100.00')|"
    "Fusing press throughput with temperature/pressure/dwell window.~Interlining "
    "fusing bonds inside a window: roughly 140-160 C, 2-4 bar, 10-20 seconds dwell for "
    "woven interlinings. Outside it the verdict names the leg that is out, because "
    "raising temperature to rescue short dwell scorches face fabric.",
    "carton-seal-tape|carton_length_cm carton_width_cm carton_height_cm overlap_cm=10 "
    "cartons:i roll_metres=100|length:positive,width:positive,height:positive,"
    "overlap:decimal,cartons:positive_int,roll_metres:positive|!2:out_of_range:carton "
    "dimensions must be positive::width <= 0 or height <= 0;per_carton_m=2 * (length + "
    "2 * overlap) / 100;total_m=per_carton_m * cartons;rolls=ceil(total_m / "
    "roll_metres)|-|tape_m_per_carton~0.001=per_carton_m;total_tape_m~0.1=total_m;"
    "rolls_required=rolls;leftover_m~0.1=rolls * roll_metres - total_m;"
    "carton_face_cm2~0.1=length * width|Sealing-tape metres and rolls for a carton "
    "quantity.",
    "polybag-size-plan|folded_length_cm folded_width_cm folded_thickness_cm "
    "clearance_cm=2 film_microns=40|length:positive,width:positive,thickness:positive,"
    "clearance:decimal,microns:positive|bag_width=width + thickness + clearance;"
    "bag_length=length + clearance * 2;area_cm2=bag_width * bag_length * 2;"
    "film_g=area_cm2 * (microns / 10000) * Decimal('0.92')|-|"
    "bag_width_cm~0.1=bag_width;bag_length_cm~0.1=bag_length;"
    "film_area_cm2~0.1=area_cm2;film_g_per_bag~0.001=film_g;"
    "bags_per_kg_film~=Decimal(1000) / film_g|Polybag dimensions and film weight for a "
    "folded garment.~Bag width wraps the folded width plus thickness, bag length is "
    "folded length plus flap clearance. Film weight from area times gauge at "
    "polyethylene density 0.92 g/cm3 gives bags per kilogram of film, the unit film is "
    "bought in.",
    "desiccant-quantity-plan|carton_cbm moisture_factor_g_per_cbm=120 sachet_g=10 "
    "cartons:i|cbm:positive,factor:positive,sachet:positive,cartons:positive_int|"
    "grams_each=cbm * factor;sachets_each=ceil(grams_each / sachet)|humid_route "
    "standard_route factor > 150|grams_per_carton~0.1=grams_each;"
    "sachets_per_carton=sachets_each;total_sachets=sachets_each * cartons;"
    "total_desiccant_kg~0.001=Decimal(sachets_each * cartons) * sachet / 1000|"
    "Desiccant sachets per carton from cube and moisture factor.~The moisture factor "
    "is grams of desiccant per cubic metre for the route and season, stated by the "
    "packaging supplier, sachets round up per carton because a part sachet cannot be "
    "shared between cartons once they are sealed.",
    "ironing-steam-use|garments:i steam_g_per_garment ironers:i efficiency_bp:bp=8500|"
    "garments:positive_int,steam_g:positive,ironers:positive_int,efficiency:bp_frac|"
    "!2:out_of_range:efficiency_bp must be positive:efficiency_bp:efficiency <= 0;"
    "total_kg=Decimal(garments) * steam_g / 1000|-|total_steam_kg~0.1=total_kg;"
    "steam_kg_per_ironer~0.1=total_kg / ironers;effective_ironers~=Decimal(ironers) * "
    "efficiency;kg_per_1000_garments~0.1=steam_g|Finishing steam kilograms and boiler "
    "load for a garment run.~Steam per garment times quantity is the batch load, "
    "spread over the ironers at planned efficiency it becomes the hourly boiler demand "
    "finishing adds to dyehouse and laundry peaks.",
    "folding-throughput-plan|folders:i seconds_per_garment efficiency_bp:bp garments:i|"
    "folders:positive_int,seconds:positive,efficiency:bp_frac,garments:positive_int|"
    "!2:out_of_range:efficiency_bp must be positive:efficiency_bp:efficiency <= 0;"
    "per_hour=Decimal(folders * 3600) * efficiency / seconds|-|"
    "garments_per_hour~=per_hour;garments_per_shift~=per_hour * 8;"
    "hours_to_clear~=Decimal(garments) / per_hour;folder_hours~=Decimal(garments) * "
    "seconds / 3600 / efficiency|Folding-table output and hours to clear a garment "
    "quantity..",
    "hanger-pack-cube|garments:i garment_thickness_cm rail_length_cm carton_cbm|"
    "garments:positive_int,thickness:positive,rail:positive,carton_cbm:positive|"
    "per_rail=int(rail / thickness);!2:out_of_range:garment_thickness_cm exceeds "
    "rail_length_cm:garment_thickness_cm:per_rail <= 0;rails=ceil(Decimal(garments) / "
    "per_rail)|-|garments_per_rail=per_rail;rails_required=rails;"
    "last_rail_garments=garments - (rails - 1) * per_rail;"
    "cbm_per_garment~0.0001=carton_cbm / per_rail;total_cbm~0.001=carton_cbm * rails|"
    "Hanger-packed garments per rail and carton cube per garment.~Garments on hangers "
    "pack by thickness along the rail, the cube figure compares hanger pack against "
    "flat pack for freight, where hanger garments usually cost two to three times the "
    "volume.",
)

FINISHING_MODEL_CALCS = _FINISHING_ROWS_1

DENIM_FINISHING_MODELS_CALCS = model_rows(
    "production",
    "denim-stone-ratio|stone_kg garment_kg|stone:positive,garments:positive|"
    "ratio=stone / garments|stone_heavy stone_balanced ratio > 1|"
    "stone_ratio~0.001=ratio;stone_per_garment_kg~0.001=stone / garments|Stone load "
    "against garment weight for abrasion balance..",
    "denim-cellulase-dose|dose_g_per_litre bath_litres garment_kg|dose:positive,"
    "bath:positive,garments:positive|total_g=dose * bath;per_kg=total_g / garments|"
    "enzyme_strong enzyme_standard per_kg > 15|enzyme_total_g~=total_g;"
    "enzyme_g_per_kg~=per_kg|Cellulase dose stated per garment kilogram at bath "
    "volume..",
    "denim-ozone-fade|ozone_minutes fade_per_minute_bp target_fade_bp:bp|"
    "minutes:positive,rate:positive,target:bp_frac|achieved_bp=minutes * rate;"
    "needed=target * 10000 / rate|ozone_reached ozone_short achieved_bp >= target * "
    "10000|achieved_fade_bp~1=achieved_bp;minutes_needed~0.1=needed|Ozone exposure "
    "minutes to reach a stated fade target..",
    "denim-whisker-depth|whisker_mm thigh_width_cm|whisker:positive,thigh:positive|"
    "share=whisker / (thigh * 10) * 100|whisker_deep whisker_soft share > 5|"
    "whisker_share_pct~=share;whisker_mm~0.1=whisker|Whisker crease depth against "
    "thigh width for hand-sanding guides..",
    "denim-laser-power|power_w speed_mm_per_second passes:i|power:positive,"
    "speed:positive,passes:positive_int|per_pass=power / speed;total=per_pass * passes|"
    "laser_burn_risk laser_safe total > 2|energy_j_per_mm~0.001=total;"
    "energy_per_pass~0.001=per_pass|Laser energy per millimetre across stated passes..",
    "denim-spray-pp-dose|solution_ml garments:i concentration_bp:bp|solution:positive,"
    "garments:positive_int,strength:bp_frac|per_garment=solution / garments;"
    "active=per_garment * strength|pp_strong pp_standard active > 2|"
    "solution_ml_per_garment~0.1=per_garment;active_ml_per_garment~0.001=active|"
    "Potassium permanganate spray volume and active dose per garment..",
    "denim-back-coating|coating_gsm fabric_gsm add_on_bp:bp|coating:positive,"
    "fabric:positive,add_on:bp_frac|added=fabric * add_on;total=fabric + added|"
    "coating_heavy coating_light added > coating|added_gsm~0.1=added;"
    "total_gsm~0.1=total|Resin back-coating add-on weight against base denim weight..",
    "denim-rinse-water|rinse_litres garment_kg rinses:i|litres:positive,"
    "garments:positive,rinses:positive_int|total=litres * rinses;per_kg=total / "
    "garments|rinse_thirsty rinse_lean per_kg > 30|total_rinse_litres~=total;"
    "litres_per_kg~=per_kg|Rinse water per garment kilogram across the rinse sequence..",
    "denim-tint-uptake|dye_g fabric_kg exhaustion_bp:bp|dye:positive,fabric:positive,"
    "exhaustion:bp_frac|on_fabric=dye * exhaustion;per_kg=on_fabric / fabric|tint_deep "
    "tint_pale per_kg > 5|dye_on_fabric_g~=on_fabric;dye_g_per_kg~=per_kg|Tint dye "
    "exhausted onto fabric against dosed amount..",
    "denim-abrasion-loss|initial_gsm final_gsm|initial:positive,final:positive|"
    "loss=initial - final;share=loss / initial * 100|abrasion_severe abrasion_mild "
    "share > 8|mass_loss_gsm~0.1=loss;mass_loss_pct~=share|Mass loss share after stone "
    "abrasion against starting weight..",
    "denim-crease-retention|pressed_angle_deg recovered_angle_deg|pressed:positive,"
    "recovered:positive|retained=recovered / pressed * 100|crease_held crease_relaxed "
    "retained >= 80|retention_pct~=retained;angle_lost_deg~0.1=recovered - pressed|"
    "Crease angle retained after recovery against pressed angle..",
    "denim-shrink-compensation|target_length_cm shrinkage_bp:bp|target:positive,"
    "shrinkage:bp_frac|cut=target / (1 - shrinkage);allowance=cut - target|"
    "shrinkage_high shrinkage_standard shrinkage > Decimal('0.08')|"
    "cut_length_cm~0.1=cut;allowance_cm~0.1=allowance|Cut length allowance so washed "
    "length lands on target..",
    "denim-hem-twist|twist_cm inseam_cm|twist:decimal,inseam:positive|share=abs(twist) "
    "/ inseam * 100|twist_reject twist_accepted share > 3|twist_share_pct~=share;"
    "twist_cm~0.1=twist|Leg twist share of inseam after wash for skew control..",
    "denim-pocket-stain|stain_area_cm2 pocket_area_cm2|stain:positive,pocket:positive|"
    "coverage=stain / pocket * 100|stain_visible stain_clean coverage > 10|"
    "stain_coverage_pct~=coverage;clean_area_cm2~0.1=pocket - stain|Pocket staining "
    "coverage after spray and neutralising..",
    "denim-dryer-load|wet_kg dryer_capacity_kg cycle_minutes|wet:positive,"
    "capacity:positive,cycle:positive|load_share=wet / capacity * 100;per_hour=wet * "
    "60 / cycle|dryer_overloaded dryer_balanced load_share > 90|"
    "load_share_pct~=load_share;kg_per_hour~0.1=per_hour|Dryer load share and garments "
    "dried per hour at cycle time..",
    "denim-manual-scrape-rate|garments:i scrape_minutes_per_garment operators:i|"
    "garments:positive_int,minutes:positive,operators:positive_int|"
    "total_minutes=garments * minutes;per_operator_hour=Decimal(60) / minutes|"
    "scrape_bottleneck scrape_flowing total_minutes > operators * 480|"
    "total_scrape_minutes~=total_minutes;garments_per_operator_hour~=per_operator_hour|"
    "Manual scraping throughput per operator shift hour..",
)

BRIDAL_FINISHING_CALCS = comparison_rows(
    "production",
    Comparison(
        name="ski-powder-skirt",
        params="powder_skirt_cm waist_cm",
        held="powder_sealed",
        low="powder_open",
        test="a>=b",
        field="ease_cm~0.1=a - b",
        summary="Powder skirt circumference ease over the waist.",
    ),
    Comparison(
        name="ski-boot-gaiter",
        params="gaiter_height_cm boot_height_cm",
        held="gaiter_seals",
        low="gaiter_short",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Internal gaiter height against boot shaft height.",
    ),
    Comparison(
        name="bridal-train-proportion",
        params="train_length_m skirt_length_m",
        reads="decimal positive",
        held="train_cathedral",
        low="train_chapel",
        test="a>=b",
        field="train_ratio~0.001=a / b",
        summary="Train length proportion of skirt length by style class.",
    ),
    Comparison(
        name="bridal-veil-length",
        params="veil_length_cm bride_height_cm",
        held="veil_floor",
        low="veil_fingertip",
        test="a>=b",
        field="veil_share_pct=pct(a, b)",
        summary="Veil length against bride height for fingertip or floor class.",
    ),
    Comparison(
        name="bridal-satin-weight",
        params="satin_gsm:i required_gsm:i",
        held="satin_structured",
        low="satin_fluid",
        test="a>=b",
        field="margin_gsm=a - b",
        summary="Satin weight against the gown structure requirement.",
    ),
    Comparison(
        name="tailoring-lapel-proportion",
        params="lapel_width_cm chest_cm",
        held="lapel_wide",
        low="lapel_standard",
        test="a>=9",
        field="lapel_share_pct=pct(a, b)",
        summary="Lapel width proportion of chest measurement.",
    ),
    Comparison(
        name="tailoring-button-stance",
        params="button_stance_cm torso_cm",
        held="stance_high",
        low="stance_low",
        test="a<b/2",
        field="stance_share_pct=pct(a, b)",
        summary="Button stance position as a share of torso length.",
    ),
    Comparison(
        name="tailoring-trouser-break",
        params="trouser_break_cm shoe_height_cm",
        reads="decimal positive",
        held="break_full",
        low="break_no_break",
        test="a>=b/2",
        field="break_ratio~0.001=a / b",
        summary="Trouser hem break over the shoe.",
    ),
    Comparison(
        name="tailoring-vent-length",
        params="vent_length_cm jacket_length_cm",
        held="vent_long",
        low="vent_short",
        test="a>=b/4",
        field="vent_share_pct=pct(a, b)",
        summary="Side vent length share of jacket length.",
    ),
    Comparison(
        name="ski-pit-zip-ventilation",
        params="pit_zip_cm torso_cm",
        held="vent_ample",
        low="vent_limited",
        test="a>=30",
        field="zip_share_pct=pct(a, b)",
        summary="Underarm vent zip share of torso length.",
    ),
    Comparison(
        name="ski-cuff-adjustment",
        params="cuff_adjustment_cm wrist_cm",
        held="cuff_adjusts",
        low="cuff_fixed",
        test="a>=b/4",
        field="adjustment_share_pct=pct(a, b)",
        summary="Cuff adjustment range over glove wrist circumference.",
    ),
    Comparison(
        name="ski-bib-height",
        params="bib_height_cm torso_cm",
        held="bib_high",
        low="bib_low",
        test="a>=b/2",
        field="bib_share_pct=pct(a, b)",
        summary="Bib trouser height share of torso for powder protection.",
    ),
    "bridal-beading-rate|beading_hours bead_count:i|hours:positive,beads:positive_int|"
    "rate=Decimal(beads) / hours|beading_dense beading_standard rate >= 500|"
    "beads_per_hour~0.1=rate|Hand-beading rate from hours worked and beads applied..",
    "bridal-lace-applique|lace_metres applique_count:i motif_length_cm|lace:positive,"
    "count:positive_int,motif:positive|needed=motif * count / 100|lace_sufficient "
    "lace_short lace >= needed|needed_metres~0.01=needed;margin_metres~0.01=lace - "
    "needed|Lace applique motifs cut from the stated lace length..",
    "bridal-corsetry-boning|corsetry_bones:i bone_length_cm|bones:positive_int,"
    "length:positive|total=length * bones|corsetry_structured corsetry_light bones >= "
    "12|total_boning_cm~0.1=total|Total boning length across the corsetry channels..",
    "bridal-bustle-load|bustle_points:i train_weight_kg|points:positive_int,"
    "weight:positive|per_point=weight / points|bustle_secure bustle_strained per_point "
    "<= Decimal('0.5')|kg_per_point~0.001=per_point|Train weight carried per bustle "
    "point..",
    "bridal-fitting-schedule|fitting_count:i alteration_hours|fittings:positive_int,"
    "hours:positive|-|fittings_intensive fittings_standard fittings >= 4|"
    "hours_per_fitting~0.01=hours / fittings|Alteration hours per fitting across the "
    "schedule..",
    "tailoring-chest-ease|chest_cm jacket_chest_cm ease_cm|chest:positive,"
    "jacket:positive,ease:decimal|actual=jacket - chest|chest_ease_held chest_tight "
    "actual >= ease|actual_ease_cm~0.1=actual;margin_cm~0.1=actual - ease|Jacket chest "
    "ease over body chest against the house ease..",
    "tailoring-shoulder-line|shoulder_cm jacket_shoulder_cm|shoulder:positive,"
    "jacket:positive|-|shoulder_extended shoulder_natural jacket > shoulder|"
    "extension_cm~0.1=jacket - shoulder|Jacket shoulder extension beyond the natural "
    "shoulder..",
    "tailoring-cuff-show|sleeve_length_cm shirt_cuff_cm|sleeve:positive,cuff:positive|"
    "show=cuff - sleeve|cuff_shows cuff_hidden Decimal(1) <= show <= 2|"
    "show_cm~0.1=show|Shirt cuff showing beyond the jacket sleeve..",
    "tailoring-canvas-structure|canvas_layers:i chest_cm|layers:positive_int,"
    "chest:positive|-|canvas_full canvas_half layers >= 3|layers=layers;"
    "chest_cm~0.1=chest|Canvas layers against chest size for structure class..",
    "ski-insulation-rating|insulation_gsm:i temperature_c:s|gsm:positive_int,"
    "temp:decimal|-|ski_warm ski_standard gsm >= 100 and temp <= -10|"
    "gsm_per_degree~0.01=Decimal(gsm) / max(abs(temp), Decimal(1))|Insulation weight "
    "against the rated temperature class..",
    "ski-helmet-hood-fit|helmet_circumference_cm hood_circumference_cm|helmet:positive,"
    "hood:positive|-|hood_fits_helmet hood_tight hood >= helmet|clearance_cm~0.1=hood "
    "- helmet|Hood circumference clearance over the helmet..",
    "ski-pass-pocket|pocket_count:i pass_pocket_cm|pockets:positive_int,"
    "pass_pocket:positive|-|pass_ready pass_tight pass_pocket >= 9|pockets=pockets;"
    "margin_cm~0.1=pass_pocket - 9|Ski pass pocket provision and card fit..",
)
