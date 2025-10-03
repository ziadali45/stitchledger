"""Denim finishing arithmetic: stone, enzyme, ozone, laser and spray.

Dry and wet denim processes state their dose, exposure and
load models so wash recipes compare on numbers, not habit.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
    "denim-stone-ratio|stone_kg garment_kg|stone:positive:stone_kg,"
    "garments:positive:garment_kg|ratio=stone / garments|stone_heavy stone_balanced ratio > 1|"
    "stone_ratio=v.quantize(ratio, '0.001');stone_per_garment_kg=v.quantize(stone / garments, "
    "'0.001')|Stone load against garment weight for abrasion balance..",
    "denim-cellulase-dose|dose_g_per_litre bath_litres garment_kg|"
    "dose:positive:dose_g_per_litre,bath:positive:bath_litres,garments:positive:garment_kg|"
    "total_g=dose * bath;per_kg=total_g / garments|enzyme_strong enzyme_standard per_kg > 15|"
    "enzyme_total_g=v.quantize(total_g);enzyme_g_per_kg=v.quantize(per_kg)|Cellulase dose "
    "stated per garment kilogram at bath volume..",
    "denim-ozone-fade|ozone_minutes fade_per_minute_bp target_fade_bp:bp|"
    "minutes:positive:ozone_minutes,rate:positive:fade_per_minute_bp,"
    "target:bp_frac:target_fade_bp|achieved_bp=minutes * rate;needed=target * 10000 / rate|"
    "ozone_reached ozone_short achieved_bp >= target * 10000|"
    "achieved_fade_bp=v.quantize(achieved_bp, '1');minutes_needed=v.quantize(needed, '0.1')|"
    "Ozone exposure minutes to reach a stated fade target..",
    "denim-whisker-depth|whisker_mm thigh_width_cm|whisker:positive:whisker_mm,"
    "thigh:positive:thigh_width_cm|share=whisker / (thigh * 10) * 100|whisker_deep "
    "whisker_soft share > 5|whisker_share_pct=v.quantize(share);whisker_mm=v.quantize(whisker, "
    "'0.1')|Whisker crease depth against thigh width for hand-sanding guides..",
    "denim-laser-power|power_w speed_mm_per_second passes:i|power:positive:power_w,"
    "speed:positive:speed_mm_per_second,passes:positive_int:passes|per_pass=power / speed;"
    "total=per_pass * passes|laser_burn_risk laser_safe total > 2|"
    "energy_j_per_mm=v.quantize(total, '0.001');energy_per_pass=v.quantize(per_pass, '0.001')|"
    "Laser energy per millimetre across stated passes..",
    "denim-spray-pp-dose|solution_ml garments:i concentration_bp:bp|"
    "solution:positive:solution_ml,garments:positive_int:garments,"
    "strength:bp_frac:concentration_bp|per_garment=solution / garments;active=per_garment * "
    "strength|pp_strong pp_standard active > 2|solution_ml_per_garment=v.quantize(per_garment, "
    "'0.1');active_ml_per_garment=v.quantize(active, '0.001')|Potassium permanganate spray "
    "volume and active dose per garment..",
    "denim-back-coating|coating_gsm fabric_gsm add_on_bp:bp|coating:positive:coating_gsm,"
    "fabric:positive:fabric_gsm,add_on:bp_frac:add_on_bp|added=fabric * add_on;total=fabric + "
    "added|coating_heavy coating_light added > coating|added_gsm=v.quantize(added, '0.1');"
    "total_gsm=v.quantize(total, '0.1')|Resin back-coating add-on weight against base denim "
    "weight..",
    "denim-rinse-water|rinse_litres garment_kg rinses:i|litres:positive:rinse_litres,"
    "garments:positive:garment_kg,rinses:positive_int:rinses|total=litres * rinses;"
    "per_kg=total / garments|rinse_thirsty rinse_lean per_kg > 30|"
    "total_rinse_litres=v.quantize(total);litres_per_kg=v.quantize(per_kg)|Rinse water per "
    "garment kilogram across the rinse sequence..",
    "denim-tint-uptake|dye_g fabric_kg exhaustion_bp:bp|dye:positive:dye_g,"
    "fabric:positive:fabric_kg,exhaustion:bp_frac:exhaustion_bp|on_fabric=dye * exhaustion;"
    "per_kg=on_fabric / fabric|tint_deep tint_pale per_kg > 5|"
    "dye_on_fabric_g=v.quantize(on_fabric);dye_g_per_kg=v.quantize(per_kg)|Tint dye exhausted "
    "onto fabric against dosed amount..",
    "denim-abrasion-loss|initial_gsm final_gsm|initial:positive:initial_gsm,"
    "final:positive:final_gsm|loss=initial - final;share=loss / initial * 100|abrasion_severe "
    "abrasion_mild share > 8|mass_loss_gsm=v.quantize(loss, '0.1');"
    "mass_loss_pct=v.quantize(share)|Mass loss share after stone abrasion against starting "
    "weight..",
    "denim-crease-retention|pressed_angle_deg recovered_angle_deg|"
    "pressed:positive:pressed_angle_deg,recovered:positive:recovered_angle_deg|"
    "retained=recovered / pressed * 100|crease_held crease_relaxed retained >= 80|"
    "retention_pct=v.quantize(retained);angle_lost_deg=v.quantize(recovered - pressed, '0.1')|"
    "Crease angle retained after recovery against pressed angle..",
    "denim-shrink-compensation|target_length_cm shrinkage_bp:bp|"
    "target:positive:target_length_cm,shrinkage:bp_frac:shrinkage_bp|cut=target / (1 - "
    "shrinkage);allowance=cut - target|shrinkage_high shrinkage_standard shrinkage > "
    "Decimal('0.08')|cut_length_cm=v.quantize(cut, '0.1');allowance_cm=v.quantize(allowance, "
    "'0.1')|Cut length allowance so washed length lands on target..",
    "denim-hem-twist|twist_cm inseam_cm|twist:decimal:twist_cm,inseam:positive:inseam_cm|"
    "share=abs(twist) / inseam * 100|twist_reject twist_accepted share > 3|"
    "twist_share_pct=v.quantize(share);twist_cm=v.quantize(twist, '0.1')|Leg twist share of "
    "inseam after wash for skew control..",
    "denim-pocket-stain|stain_area_cm2 pocket_area_cm2|stain:positive:stain_area_cm2,"
    "pocket:positive:pocket_area_cm2|coverage=stain / pocket * 100|stain_visible stain_clean "
    "coverage > 10|stain_coverage_pct=v.quantize(coverage);clean_area_cm2=v.quantize(pocket - "
    "stain, '0.1')|Pocket staining coverage after spray and neutralising..",
    "denim-dryer-load|wet_kg dryer_capacity_kg cycle_minutes|wet:positive:wet_kg,"
    "capacity:positive:dryer_capacity_kg,cycle:positive:cycle_minutes|load_share=wet / "
    "capacity * 100;per_hour=wet * 60 / cycle|dryer_overloaded dryer_balanced load_share > 90|"
    "load_share_pct=v.quantize(load_share);kg_per_hour=v.quantize(per_hour, '0.1')|Dryer load "
    "share and garments dried per hour at cycle time..",
    "denim-manual-scrape-rate|garments:i scrape_minutes_per_garment operators:i|"
    "garments:positive_int:garments,minutes:positive:scrape_minutes_per_garment,"
    "operators:positive_int:operators|total_minutes=garments * minutes;"
    "per_operator_hour=Decimal(60) / minutes|scrape_bottleneck scrape_flowing total_minutes > "
    "operators * 480|total_scrape_minutes=v.quantize(total_minutes);"
    "garments_per_operator_hour=v.quantize(per_operator_hour)|Manual scraping throughput per "
    "operator shift hour..",
)

DENIM_FINISHING_MODELS_CALCS: tuple[Calc, ...] = C.calcs
