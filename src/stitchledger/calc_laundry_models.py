"""Garment laundry arithmetic: load, dose, extraction and drying.

Wash recipes state chemistry; these models judge the machine load
and consumables around them. Load ratio against rated capacity,
enzyme and softener dose on weight of fabric, pumice consumption
over reuse cycles, hydro-extractor moisture against target, dryer
loads in a shift, and bleach dilution from stock strength. Money is
integer cents; doses are exact Decimal products of stated rates.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

LAUNDRY_MODEL_CALCS = model_rows("production",
    "enzyme-dose-plan|garment_kg dose_pct_owf bath_litres enzyme_cost_cents_per_kg:i|"
    "garment:positive,dose_pct:positive,bath:positive,cost_per_kg:positive_int|"
    "!2:out_of_range:dose_pct_owf must be below 100:dose_pct_owf:dose_pct >= 100;"
    "enzyme_kg=garment * dose_pct / 100|='enzyme_dosed'|enzyme_kg~0.001;"
    "concentration_g_per_litre~=enzyme_kg * 1000 / bath;liquor_ratio~=bath / garment;"
    "enzyme_cost_cents=ceil(enzyme_kg * cost_per_kg);"
    "cost_per_garment_kg_cents~=enzyme_kg * cost_per_kg / garment|Enzyme dose on "
    "weight of fabric, concentration and cost.",
    "stone-wash-pumice|garments:i pumice_kg_per_garment reuse_cycles:i "
    "pumice_cost_cents_per_kg:i|garments:positive_int,per_garment:positive,"
    "cycles:positive_int,cost_per_kg:positive_int|gross=Decimal(garments) * "
    "per_garment;net=gross / cycles|='pumice_costed'|gross_pumice_kg~0.1=gross;"
    "net_pumice_kg~0.1=net;net_kg_per_garment~0.001=net / garments;"
    "pumice_cost_cents=ceil(net * cost_per_kg)|Pumice consumption over reuse cycles, "
    "net of recovered stone.",
    "softener-dose-cost|garment_kg dose_ml_per_kg bath_litres "
    "softener_cost_cents_per_litre:i|garment:positive,dose_ml:positive,bath:positive,"
    "cost_per_litre:positive_int|total_ml=garment * dose_ml;litres=total_ml / 1000|"
    "='softener_dosed'|softener_ml~0.1=total_ml;softener_litres~0.001=litres;"
    "concentration_ml_per_litre~=total_ml / bath;liquor_ratio~=bath / garment;"
    "softener_cost_cents=ceil(litres * cost_per_litre)|Softener dose by garment weight,"
    " bath concentration and cost.",
    "bleach-strength-dilution|stock_strength_bp:bp target_strength_bp:bp bath_litres|"
    "stock:bp_frac,target:bp_frac,bath:positive|!2:out_of_range:target_strength_bp "
    "must be positive and below stock strength::stock <= 0 or target <= 0 or target >= "
    "stock;stock_litres=bath * target / stock|='dilution_planned'|stock_litres~;"
    "water_litres~=bath - stock_litres;dilution_ratio~=stock / target;"
    "stock_share_pct=pct(stock_litres, bath)|Stock bleach volume to dilute to target "
    "bath strength.",
    "dryer-capacity-plan|wet_kg dryer_capacity_kg cycle_minutes dryers:i "
    "shift_minutes:i=480|wet:positive,capacity:positive,cycle:positive,"
    "dryers:positive_int,shift:positive_int|loads=ceil(wet / capacity);"
    "rounds=ceil(Decimal(loads) / dryers);minutes_needed=Decimal(rounds) * cycle;"
    "capacity_kg=capacity * dryers * (Decimal(shift) / cycle)|capacity_sufficient "
    "capacity_shortfall minutes_needed <= shift|loads=loads;rounds=rounds;"
    "minutes_needed~0.1;shift_capacity_kg~0.1=capacity_kg;"
    "utilisation_pct=pct(minutes_needed, Decimal(shift))|Dryer loads and shift minutes "
    "to clear a wet batch.~Loads round up: a part load still occupies a dryer for a "
    "full cycle. Minutes needed spread loads across dryers in whole cycles, so three "
    "loads on two dryers is two cycle times, not one and a half.",
    "denim-stone-wash-load|garments:i garment_weight_kg machine_capacity_kg|"
    "garments:positive_int,unit_kg:positive,capacity_kg:positive|"
    "total_kg=Decimal(garments) * unit_kg;batches=ceil(total_kg / capacity_kg)|"
    "wash_overloaded wash_planned total_kg > capacity_kg * batches|total_kg~0.1;"
    "batches=batches;kg_per_batch~0.1=total_kg / batches;load_pct~=total_kg * 100 / "
    "(capacity_kg * batches)|Stone-wash batches and load share for a denim "
    "order.~Denim washes by weight, not pieces: garment count times unit weight over "
    "rated machine capacity states the batch count, and a part batch still occupies a "
    "full cycle of water and time.",
    "denim-enzyme-dose|fabric_kg dose_g_per_kg enzyme_rate_cents_per_kg:m|"
    "fabric_kg:positive,dose_g:positive,rate_cents:positive_int|enzyme_g=fabric_kg * "
    "dose_g;cost_cents=ceil(enzyme_g * rate_cents / 1000)|enzyme_dear enzyme_standard "
    "cost_cents > 50000|enzyme_grams~0.1=enzyme_g;enzyme_cost_cents=cost_cents;"
    "cents_per_kg_fabric~=Decimal(cost_cents) / fabric_kg|Cellulase dose and cost for "
    "a denim enzyme wash.~Dose is stated on weight of fabric, so grams scale with the "
    "load, cost at the enzyme rate states whether the bio-stone route really undercuts "
    "pumice on this order.",
    "denim-bleach-neutraliser|bleach_litres neutraliser_g_per_litre|bleach:positive,"
    "grams_per_litre:positive|total_g=bleach * grams_per_litre|quench_large "
    "quench_standard total_g > 5000|neutraliser_grams~0.1=total_g;"
    "neutraliser_kg~0.001=total_g / 1000|Neutraliser grams to quench a bleach bath "
    "before discharge.~Residual hypochlorite keeps eating fibre after the wash stops, "
    "neutraliser dosed per litre of bleach states the quench the operator weighs out "
    "before the bath drains.",
    "denim-whisker-time|garments:i minutes_each operators:i|garments:positive_int,"
    "minutes_each:positive,operators:positive_int|total_minutes=Decimal(garments) * "
    "minutes_each;elapsed=total_minutes / operators|dry_process_gate dry_process_held "
    "elapsed > 480|total_minutes~0.1;elapsed_hours~=elapsed / 60;"
    "garments_per_operator_hour~=Decimal(60) / minutes_each|Hand-sanding elapsed hours "
    "for whisker and fading work.~Whiskers are operator-paced, so total minutes over "
    "operators is elapsed time, against a shift it states whether the dry process "
    "gates the wash schedule.",
    "denim-water-per-garment|bath_litres rinses:i garments:i|bath:positive,"
    "rinses:nonnegative_int,garments:positive_int|total_litres=bath * (1 + rinses);"
    "per_garment=total_litres / garments|water_heavy water_held per_garment > 70|"
    "total_litres~0.1;litres_per_garment~0.1=per_garment;fills=1 + rinses|Wash and "
    "rinse water litres charged to each garment.~Bath volume times fills (wash plus "
    "rinses) over garments is the water footprint buyers audit, stated per garment it "
    "compares recipes without hiding behind batch size.",
    "hydro-extractor-moisture|wet_kg dry_kg target_moisture_bp:bp=6000|wet:positive,"
    "dry:positive,target:bp_frac|!2:out_of_range:wet_kg must be at least "
    "dry_kg:wet_kg:wet < dry;!2:out_of_range:target_moisture_bp must be inside "
    "0..20000::target < 0 or target > 2;moisture=(wet - dry) / dry;target_wet=dry * (1 "
    "+ target);to_remove=max(wet - target_wet, Decimal(0))|extraction_sufficient "
    "extraction_shortfall moisture <= target|moisture_pct~=moisture * 100;"
    "target_moisture_pct~=target * 100;water_held_kg~0.1=wet - dry;"
    "water_to_remove_kg~0.1=to_remove;weight_at_target_kg~0.1=target_wet|Moisture "
    "content after extraction against a drying target.~Moisture is water over dry "
    "weight, the basis dryer energy answers to. Water still to remove is wet weight "
    "less the weight at target moisture, every kilogram named here is a kilogram the "
    "dryer does not have to evaporate if extraction improves.",
    "denim-shrinkage-grade|before_cm after_cm tolerance_bp:bp|before:positive,"
    "after:positive,tolerance:bp_frac|!2:out_of_range:after length cannot exceed "
    "before length:after_cm:after > before;shrink=(before - after) / before|"
    "shrinkage_beyond_tolerance shrinkage_within shrink > tolerance|"
    "shrinkage_pct~=shrink * 100;lost_cm~=before - after;tolerance_pct~=tolerance * "
    "100|Wash shrinkage share against the buyer's tolerance.~Shrinkage is lost length "
    "over the pre-wash length, against tolerance it decides whether the size spec "
    "survives the wash recipe or the pattern allowance has to grow.",
    "denim-pumice-reuse|pumice_kg loss_bp:bp cycles:i|pumice_kg:positive,loss:bp_frac,"
    "cycles:positive_int|!2:out_of_range:loss cannot reach the whole "
    "charge:loss_bp:loss >= 1;remaining=pumice_kg * (1 - loss) ** cycles|pumice_spent "
    "pumice_serviceable remaining < pumice_kg / 2|remaining_kg~0.1=remaining;"
    "lost_kg~0.1=pumice_kg - remaining;retained_pct~=remaining * 100 / pumice_kg|"
    "Pumice remaining after repeated stone-wash cycles.~Stones lose a share of their "
    "mass each cycle to abrasion and screening, compounding the retained share states "
    "when the charge must be topped up to keep the wash effect.",
    "denim-colour-loss|initial_lightness after_lightness target_delta|initial:positive,"
    "after:positive,target:positive|!2:out_of_range:after lightness cannot fall below "
    "initial:after_lightness:after < initial;delta=after - initial|fade_beyond_target "
    "fade_within_target delta > target|lightness_delta~=delta;delta_vs_target~=delta - "
    "target;fade_share_pct~=delta * 100 / target|Lightness gain from washing against "
    "the target fade.~Washing lifts lightness as indigo leaves, the gain against the "
    "buyer's target delta states whether the recipe under- or over-fades before bulk "
    "approval is signed.",
    "wash-load-ratio|garment_kg machine_capacity_kg liquor_ratio|garment:positive,"
    "capacity:positive,liquor:positive|load=pct(garment, capacity)|='overloaded' if "
    "load > 100 else 'underloaded' if load < 60 else 'load_optimal'|load_pct=load;"
    "bath_litres~0.1=garment * liquor;headroom_kg~0.1=capacity - garment;"
    "garments_at_capacity_note='capacity is rated dry garment weight'|Machine load "
    "against rated capacity, with bath water stated.~An overloaded washer cannot "
    "tumble, so wash effect falls however correct the recipe, an underloaded one "
    "wastes water, chemical and steam per garment. Liquor ratio gives bath litres "
    "directly from garment weight."
)
