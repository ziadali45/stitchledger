"""Dyehouse arithmetic: water, effluent, colour match and dosing.

Wet processing spends water, chemicals and re-dyes. These
calculators state litres per kilogram, effluent load, colour
difference against tolerance, lab-dip approval, right-first-time
rate and dosing accuracy so the dyehouse is managed on numbers.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

DYEHOUSE_MODEL_CALCS = model_rows(
    "production",
    "dyehouse-water-per-kg|water_litres fabric_kg batches:i|water_litres:positive,"
    "fabric_kg:positive,batch_count:positive_int|per_kg=water_litres / fabric_kg|"
    "water_heavy water_standard per_kg > 80|litres_per_kg~=per_kg;"
    "litres_per_batch~=water_litres / batch_count;kg_per_batch~=fabric_kg / "
    "batch_count|Process water per kilogram of fabric over stated batches.~Litres per "
    "kilogram is the dyehouse efficiency figure buyers audit, per batch it states what "
    "one machine load drinks before rinsing discipline is even discussed.",
    "dyehouse-effluent-load|effluent_litres cod_mg_litre fabric_kg|"
    "effluent_litres:positive,cod_mg:positive,fabric_kg:positive|"
    "cod_kg=effluent_litres * cod_mg / 1000000|effluent_heavy effluent_standard cod_kg "
    "/ fabric_kg > Decimal('0.05')|cod_kg~0.0001;cod_g_per_kg_fabric~=cod_kg * 1000 / "
    "fabric_kg;effluent_litres_per_kg~=effluent_litres / fabric_kg|Effluent COD load "
    "in kilograms and per kilogram of fabric.~Concentration times volume is the load "
    "the treatment plant must remove, per kilogram of fabric it compares recipes and "
    "machines on environmental cost, not just shade.",
    "chemical-dosing-accuracy|target_g actual_g tolerance_bp:bp|target_g:positive,"
    "actual_g:positive,tolerance_share:bp_frac|error_g=actual_g - target_g;"
    "error_share=abs(error_g) / target_g|dosing_off dosing_held error_share > "
    "tolerance_share|error_g~;error_pct~=error_share * 100;tolerance_g~=target_g * "
    "tolerance_share|Chemical dosing error against target and tolerance share.~Dosing "
    "error in grams and percent states whether the dispensing system holds recipe "
    "tolerance, shade variation traced to dosing is preventable variation.",
    "dye-recipe-bath-plan|fabric_kg liquor_ratio dye_pct_bp:bp|fabric_kg:positive,"
    "liquor_ratio:positive,dye_share:bp_frac|bath_litres=fabric_kg * liquor_ratio|"
    "bath_large bath_standard liquor_ratio > 10|bath_litres~;dye_kg~0.0001=fabric_kg * "
    "dye_share;dye_g_per_litre~0.0001=fabric_kg * dye_share * 1000 / bath_litres|Dye "
    "bath volume and dye mass from liquor ratio and shade depth.~Liquor ratio times "
    "fabric mass is bath volume, dye percent on weight of fabric is dye mass. Both "
    "together are the recipe scaled to the machine load without a spreadsheet.",
    "dyehouse-steam-cost|steam_kg fabric_kg steam_cost_per_kg:m|steam_kg:positive,"
    "fabric_kg:positive,steam_rate:positive_int|total_cents=ceil(steam_kg * "
    "steam_rate)|steam_heavy steam_standard steam_kg / fabric_kg > 3|"
    "steam_per_kg_fabric~=steam_kg / fabric_kg;total_cents=total_cents;"
    "cents_per_kg_fabric~=Decimal(total_cents) / fabric_kg|Steam consumption and cost "
    "per kilogram of dyed fabric.~Heating liquor is the dyehouse energy bill, steam "
    "per kilogram and its cost compare machines and heat recovery on the figure that "
    "reaches the garment cost.",
    "shade-fastness-risk|shade_depth_bp:bp wash_cycles:i fastness_grade|"
    "depth_share:bp_frac,wash_count:positive_int,grade:positive|exposure=depth_share * "
    "wash_count|fastness_at_risk fastness_held exposure > Decimal('0.5') and grade < 4|"
    "exposure_index~0.0001=exposure;fastness_grade~=grade;wash_cycles=wash_count|Shade "
    "depth and wash exposure against held fastness grade.~Deep shades washed often are "
    "where fastness fails first, exposure index against grade states which orders need "
    "the extra fixation step before bulk dyeing commits.",
    "chemical-cost-per-kg|chemical_kg price_per_kg:m fabric_kg|chemical_kg:positive,"
    "price_cents:positive_int,fabric_kg:positive|total_cents=ceil(chemical_kg * "
    "price_cents)|chemical_dear chemical_standard total_cents / fabric_kg > 100|"
    "total_cents=total_cents;cents_per_kg_fabric~=Decimal(total_cents) / fabric_kg;"
    "chemical_g_per_kg_fabric~=chemical_kg * 1000 / fabric_kg|Chemical cost per "
    "kilogram of fabric at stated consumption.~Auxiliaries and dyes priced per "
    "kilogram of fabric are the wet-processing cost line, against fabric value it "
    "states whether chemistry or cloth drives the garment cost.",
    "rinse-water-plan|rinse_litres fabric_kg rinse_stages:i|rinse_litres:positive,"
    "fabric_kg:positive,stage_count:positive_int|per_kg=rinse_litres / fabric_kg|"
    "rinse_heavy rinse_standard per_kg > 40|litres_per_kg~=per_kg;"
    "litres_per_stage~=rinse_litres / stage_count;litres_per_kg_stage~=per_kg / "
    "stage_count|Rinse water per kilogram and per stage after dyeing.~Rinsing is half "
    "the dyehouse water bill, litres per kilogram split by stage states where "
    "counter-flow rinsing would save before new machines are bought.",
    "colour-match-delta-e|delta_l delta_a delta_b tolerance|delta_l:decimal,"
    "delta_a:decimal,delta_b:decimal,tolerance:positive|delta_e=(delta_l * delta_l + "
    "delta_a * delta_a + delta_b * delta_b).sqrt()|shade_off shade_matched delta_e > "
    "tolerance|delta_e~0.0001;tolerance~0.0001;margin~0.0001=tolerance - delta_e|"
    "Colour difference from Lab deltas against buyer tolerance.~Delta E is the "
    "root-sum-square of lightness and chromatic differences, against tolerance it "
    "states pass or re-dye without an argument under the light box.",
    "lab-dip-approval-rate|dips:i approved:i rounds:i|dip_count:positive_int,"
    "approved_count:positive_int,round_count:positive_int|!2:out_of_range:approved "
    "cannot exceed dips:approved:approved_count > dip_count;"
    "approval_share=Decimal(approved_count) / dip_count|approval_slow approval_held "
    "approval_share < Decimal('0.3')|approval_pct~=approval_share * 100;"
    "dips_per_round~=Decimal(dip_count) / round_count;"
    "dips_per_approval~=Decimal(dip_count) / approved_count|Lab-dip approval share and "
    "dips per approval round.~Approval rate over stated rounds states how many dips "
    "the colour team burns per shade, a low rate is a recipe or communication problem "
    "measured in days of lead time.",
    "dye-batch-right-first-time|batches:i right_first_time:i redye_cost:m|"
    "batch_count:positive_int,right_count:positive_int,redye_cents:positive_int|"
    "!2:out_of_range:right_first_time cannot exceed "
    "batches:right_first_time:right_count > batch_count;"
    "right_share=Decimal(right_count) / batch_count;failed=batch_count - right_count|"
    "rft_low rft_held right_share < Decimal('0.85')|rft_pct~=right_share * 100;"
    "failed_batches=failed;redye_cost_cents=failed * redye_cents|Right-first-time "
    "dyeing rate and expected re-dye cost.~Batches that pass shade first time save a "
    "full re-dye cycle, the rate with re-dye cost per batch states what shade "
    "discipline is worth in money and machine hours.",
    "dye-machine-utilisation|machine_capacity_kg load_kg cycle_hours|"
    "capacity_kg:positive,load_kg:positive,cycle_hours:positive|"
    "!2:out_of_range:load_kg cannot exceed machine_capacity_kg:load_kg:load_kg > "
    "capacity_kg;load_share=load_kg / capacity_kg|machine_underloaded machine_loaded "
    "load_share < Decimal('0.7')|load_pct~=load_share * 100;"
    "batches_per_day~=Decimal(24) / cycle_hours;kg_per_day~=load_kg * 24 / cycle_hours|"
    "Dye machine load share and batches per day at cycle time.~Load against capacity "
    "is utilisation, cycle hours cap batches per day. Together they state whether the "
    "dyehouse bottleneck is machine size or cycle discipline.",
)

DYE_PROCESS_CALCS = model_rows(
    "production",
    "dyeing-cycle-time|start_temp_c "
    "target_temp_c heat_rate_c_per_minute hold_minutes cool_rate_c_per_minute "
    "drain_minutes=10|start:decimal,target:positive,heat_rate:positive,hold:positive,"
    "cool_rate:positive,drain:decimal|rise=max(target - start, Decimal(0));"
    "fall=max(target - Decimal(40), Decimal(0));heating=rise / heat_rate;cooling=fall "
    "/ cool_rate;total=heating + hold + cooling + drain|-|heating_minutes~0.1=heating;"
    "hold_minutes~0.1=hold;cooling_minutes~0.1=cooling;drain_minutes~0.1=drain;"
    "total_minutes~0.1=total;cycles_per_shift~=Decimal(480) / total|Dyeing cycle "
    "minutes from heating, hold, cooling and drain.",
    "dye-machine-load-plan|machine_capacity_kg fabric_kg liquor_ratio|"
    "capacity:positive,fabric:positive,ratio:positive|load_pct=pct(fabric, capacity);"
    "verdict='overloaded' if load_pct > 100 else 'optimal' if load_pct >= 70 else "
    "'underloaded'|=verdict|load_pct=load_pct;bath_litres~0.1=bath_litres(fabric, "
    "ratio);headroom_kg~0.1=capacity - fabric;batches_for_1000kg~=Decimal(1000) / "
    "fabric|Machine load percentage and bath volume for a fabric batch.",
    "bath-reuse-saving|bath_litres reuse_cycles:i salt_g_per_litre "
    "heating_kwh_per_litre=0.07|bath:positive,cycles:positive_int,salt_g:decimal,"
    "heating:decimal|-|-|water_saved_litres~0.1=bath * cycles;salt_saved_kg~0.001=bath "
    "* cycles * salt_g / 1000;heating_saved_kwh~0.1=bath * cycles * heating;"
    "fills_avoided=cycles|Water, salt and heating saved by reusing a standing "
    "bath.~Each reuse cycle saves one bath fill, the salt already dissolved in it, and "
    "the energy to heat fresh water to dyeing temperature. The saving is stated per "
    "batch run so it can be weighed against the shade-continuity risk a reused bath "
    "carries.",
    "steam-for-dye-bath|bath_litres start_temp_c target_temp_c efficiency_bp:bp=8500|"
    "bath:positive,start:decimal,target:positive,efficiency:bp_frac|"
    "!2:out_of_range:efficiency_bp must be within 1..10000:efficiency_bp:efficiency <= "
    "0 or efficiency > 1;rise=target - start;!2:out_of_range:target_temp_c must not be "
    "below start_temp_c:target_temp_c:rise < 0;energy_mj=bath * "
    "WATER_KJ_PER_LITRE_DEGREE * rise / 1000;steam_kg=energy_mj / STEAM_MJ_PER_KG / "
    "efficiency|-|temperature_rise_c~0.1=rise;energy_mj~0.1;energy_kwh~0.1=energy_mj / "
    "Decimal('3.6');steam_kg~0.1;steam_kg_per_1000_litres~0.1=steam_kg * 1000 / bath|"
    "Steam kilograms to heat a dye bath through a temperature rise.~Energy is bath "
    "litres x 4.186 kJ per degree, steam mass divides by the 2.257 MJ/kg latent heat "
    "and by boiler/heat-exchanger efficiency. The kWh equivalent lets the dyehouse "
    "compare steam against electric heating on one basis.",
    "wash-off-water|fabric_kg liquor_ratio rinses:i hot_wash_ratio=6|fabric:positive,"
    "ratio:positive,rinses:integer,hot_ratio:positive|!2:out_of_range:rinses must not "
    "be negative:rinses:rinses < 0;hot_litres=fabric * hot_ratio;rinse_litres=fabric * "
    "ratio * rinses;total=hot_litres + rinse_litres|='efficient' if total / fabric <= "
    "40 else 'standard' if total / fabric <= 60 else 'water_heavy'|"
    "hot_wash_litres~0.1=hot_litres;rinse_litres~0.1;total_litres~0.1=total;"
    "litres_per_kg~=total / fabric|Wash-off and rinse water for a dyed batch, per kg "
    "of fabric.~Reactive dyeing wash-off is where the water goes: one hot wash at the "
    "stated ratio plus cold rinses at the dyeing ratio. Litres per kilogram is the "
    "figure effluent consent and water costing share, so it is stated beside the batch "
    "total.",
)
