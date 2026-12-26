"""Fabric construction arithmetic: GSM and cover from density and count, warp and weft
consumption, roll weight, seam allowance, stripe waste, thickness, loom and knitting
output."""

from __future__ import annotations

from stitchledger.engine import model_rows

FABRIC_CONSTRUCTION_CALCS = model_rows(
    "production",
    "knitting-production|feeders:i rpm:i courses_per_cm efficiency_bp:bp hours=8 "
    "width_m=1.8 gsm=180|feeders:positive_int,rpm:positive_int,courses_per_cm:positive,"
    "efficiency:bp_frac,hours:positive,width_m:positive,gsm:positive|"
    "!2:out_of_range:efficiency_bp must be positive:efficiency_bp:efficiency <= 0;"
    "courses_per_hour=Decimal(feeders * rpm * 60) * efficiency;"
    "metres_per_hour=courses_per_hour / (courses_per_cm * 100)|-|"
    "courses_per_hour=ceil(courses_per_hour);metres_per_hour~;"
    "metres_per_shift~=metres_per_hour * hours;kg_per_shift~0.1=metres_per_hour * "
    "hours * width_m * gsm / 1000|Circular knitting output from feeders, speed and "
    "course density.",
    "warp-length-required|fabric_length_m crimp_bp:bp waste_bp:bp=200|length:positive,"
    "crimp:bp_frac,waste:bp_frac|crimped=length * (1 + crimp);beam=crimped * (1 + "
    "waste)|-|fabric_length_m~=length;crimped_length_m~=crimped;beam_length_m~=beam;"
    "extra_m~=beam - length;extra_pct=pct(beam - length, length)|Warp beam length for "
    "a fabric length, with crimp and waste.~Warp yarn travels the crimped path, so "
    "beam length is fabric length scaled by crimp, then by weaving waste (beam ends, "
    "knots and loom stops). The extra metres are stated because they are bought and "
    "sized but never leave in the cloth.",
    "seam-allowance-consumption|net_width_cm allowance_cm pieces:i length_m|"
    "net_width:positive,allowance:decimal,pieces:positive_int,length:positive|"
    "gross_width=net_width + 2 * allowance;net_area=net_width / 100 * length * pieces;"
    "gross_area=gross_width / 100 * length * pieces|-|gross_width_cm~=gross_width;"
    "net_area_m2~=net_area;gross_area_m2~=gross_area;extra_area_m2~=gross_area - "
    "net_area;extra_pct=pct(gross_area - net_area, net_area)|Extra fabric bought for "
    "seam allowances across a piece count.~``allowance_cm`` is the allowance on one "
    "side, the cut width carries it twice. The extra area over the run is what pattern "
    "engineering can win back by narrowing allowances where the seam construction "
    "allows it, stated in square metres and percent.",
    "weft-consumption|ppi width_cm length_m weft_ne|ppi:positive,width_cm:positive,"
    "length:positive,weft_ne:positive|picks=ppi * PER_METRE * length;weft_km=picks * "
    "(width_cm / 100) / 1000;weft_kg=weft_km * tex_from_ne(weft_ne) / 1000|-|"
    "picks_total=ceil(picks);weft_km~0.001;weft_kg~0.001;weft_kg_per_m~0.0001=weft_kg "
    "/ length|Weft yarn length and weight woven into a fabric length.~Picks per metre "
    "is ppi x 39.3701, each pick spans the fabric width, so total weft kilometres "
    "times tex gives kilograms. The per-metre figure is the costing input: weft cost "
    "per fabric metre is weft_kg_per_m times the yarn price per kilogram.",
    "fabric-thickness|gsm density=1.50 porosity_bp:bp=7000|gsm:positive,"
    "density:positive,porosity:bp_frac|!2:out_of_range:porosity_bp must be below "
    "10000:porosity_bp:porosity >= 1;solid_mm=gsm / (1000 * density);"
    "thickness=solid_mm / (1 - porosity)|-|solid_thickness_mm~0.001=solid_mm;"
    "thickness_mm~0.001=thickness;bulk_cm3_per_g~0.001=thickness * 1000 / gsm|Fabric "
    "thickness from GSM, fibre density and porosity.~Solid fibre thickness is "
    "gsm/(1000 x density) mm, the cloth is mostly air, so dividing by the solid "
    "fraction (one minus porosity) gives the measured thickness a press or fusing line "
    "sees. Porosity near 0.70 is typical for woven cotton.",
    "loom-production|rpm:i ppi efficiency_bp:bp hours=8|rpm:positive_int,ppi:positive,"
    "efficiency:bp_frac,hours:positive|!2:out_of_range:efficiency_bp must be "
    "positive:efficiency_bp:efficiency <= 0;picks_per_metre=ppi * PER_METRE;"
    "theoretical=Decimal(rpm * 60) / picks_per_metre;planned=theoretical * efficiency|"
    "-|picks_per_hour=ceil(Decimal(rpm * 60) * efficiency);"
    "theoretical_m_per_hour~=theoretical;metres_per_hour~=planned;"
    "metres_per_shift~=planned * hours;efficiency_loss_m~=(theoretical - planned) * "
    "hours|Loom output in metres from speed, pick density and efficiency.~Picks "
    "inserted per hour is rpm x 60 x efficiency, dividing by picks per metre (ppi x "
    "39.3701) gives metres per hour. The theoretical figure at full efficiency is "
    "stated beside the planned one so the efficiency loss is a number, not a footnote.",
    "fabric-gsm-construction|epi ppi warp_ne weft_ne crimp_bp:bp=500|epi:positive,"
    "ppi:positive,warp_ne:positive,weft_ne:positive,crimp:bp_frac|"
    "factor=Decimal('23.25') * (1 + crimp);warp_gsm=factor * epi / warp_ne;"
    "weft_gsm=factor * ppi / weft_ne;total=warp_gsm + weft_gsm|='light' if total < 120 "
    "else 'medium' if total <= 220 else 'heavy'|gsm~=total;warp_gsm~;weft_gsm~;"
    "warp_share_pct=pct(warp_gsm, total)|Fabric GSM derived from ends/picks per inch "
    "and yarn counts.~Each direction contributes density x tex grams per square metre "
    "(23.25 = 39.3701 x 590.54 / 1000), crimp lengthens both yarns, so the flat sum is "
    "scaled by one plus the crimp fraction. The warp and weft shares are stated "
    "separately because a construction that misses its GSM target is usually heavy in "
    "one direction only.",
    "cover-factor|epi ppi warp_ne weft_ne|epi:positive,ppi:positive,warp_ne:positive,"
    "weft_ne:positive|warp_cover=epi / warp_ne.sqrt();weft_cover=ppi / weft_ne.sqrt();"
    "total=warp_cover + weft_cover - warp_cover * weft_cover / 28|='open' if total < "
    "18 else 'balanced' if total <= 24 else 'tight'|warp_cover~;weft_cover~;"
    "cover_factor~=total;cover_pct=pct(total, Decimal(28))|Peirce cover factor from "
    "thread density and yarn count.~K1 = epi/sqrt(warp Ne) and K2 = ppi/sqrt(weft Ne), "
    "the fabric cover K = K1 + K2 - K1*K2/28 discounts the overlap where warp and weft "
    "cross. Below 18 the cloth is open, 18-24 is the balanced shirting range, above 24 "
    "the construction is tight and weaving efficiency usually suffers before the cover "
    "gain is worth it.",
    "fabric-roll-weight|length_m width_cm gsm|length:positive,width_cm:positive,"
    "gsm:positive|kg_per_metre=gsm * (width_cm / 100) / 1000;weight=length * "
    "kg_per_metre|='light' if gsm < 120 else 'medium' if gsm <= 220 else 'heavy'|"
    "roll_weight_kg~0.001=weight;kg_per_metre~0.0001;metres_per_kg~=Decimal(1) / "
    "kg_per_metre;area_m2~=length * width_cm / 100|Roll weight from length, width and "
    "GSM, with metres per kg..",
    "stripe-repeat-waste|repeat_cm garment_length_cm garments:i|repeat:positive,"
    "garment:positive,garments:positive_int|repeats=ceil(garment / repeat);"
    "cut_length=repeat * repeats;waste_each=cut_length - garment;"
    "waste_pct=pct(waste_each, cut_length)|='matched' if waste_each == 0 else 'minor' "
    "if waste_pct <= 5 else 'costly'|repeats_per_garment=repeats;"
    "cut_length_cm~=cut_length;waste_per_garment_cm~=waste_each;waste_pct=waste_pct;"
    "run_waste_m~=waste_each * garments / 100|Length lost matching a stripe or check "
    "repeat per garment.~A matched garment consumes whole repeats: the cut length "
    "rounds up to the next repeat boundary, and the difference is waste the marker "
    "cannot recover. A repeat that divides the garment length wastes nothing, the "
    "verdict names how much of the cloth the matching costs across the run.",
)

YARN_MODEL_CALCS = model_rows(
    "production",
    "yarn-count-convert|ne|ne:positive|tex=tex_from_ne(ne)|='fine' if ne >= 40 else "
    "'medium' if ne >= 20 else 'coarse'|ne~;tex~;denier~=tex * 9;dtex~=tex * 10;"
    "nm~=Decimal(1000) / tex|Convert English cotton count to tex, denier, dtex and Nm.",
    "yarn-diameter|ne density=1.52 packing_bp:bp=6000|ne:positive,density:positive,"
    "packing:bp_frac|!2:out_of_range:packing_bp must be within "
    "1..10000:packing_bp:packing <= 0 or packing > 1;tex=tex_from_ne(ne);area_mm2=tex "
    "/ (1000 * density * packing);diameter=2 * (area_mm2 / PI).sqrt()|-|tex~;"
    "area_mm2~0.0001;diameter_mm~0.001=diameter;diameter_inch~0.0001=diameter / "
    "Decimal('25.4')|Yarn diameter from count, fibre density and packing fraction.~The "
    "yarn cross-section is tex/(1000 x density x packing) mm2: linear density over the "
    "effective density of the packed fibres. Cotton packs near 0.60 at density 1.52 "
    "g/cm3, a loftier yarn states a lower packing fraction and reads thicker at the "
    "same count, which is what reed and dent calculations need.",
    "twist-multiplier|tpi ne|tpi:positive,ne:positive|multiplier=tpi / ne.sqrt()|"
    "='soft' if multiplier < Decimal('3.2') else 'standard' if multiplier <= "
    "Decimal('4.2') else 'hard'|twist_multiplier~0.001=multiplier;"
    "turns_per_metre~0.1=tpi * PER_METRE;helix_turns_per_cm~0.001=tpi / "
    "Decimal('2.54')|Twist multiplier from turns per inch and cotton count.~TM = "
    "tpi/sqrt(Ne) normalises twist across counts: under 3.2 is a soft hosiery twist, "
    "3.2-4.2 the standard weaving range, above 4.2 a hard twist that buys strength "
    "with torque and cost.",
    "yarn-breaking-force|ne tenacity_cn_per_tex|ne:positive,tenacity:positive|"
    "tex=tex_from_ne(ne);force_cn=tenacity * tex|='weak' if tenacity < 12 else "
    "'standard' if tenacity <= 18 else 'strong'|tex~;breaking_force_cn~0.1=force_cn;"
    "breaking_force_kgf~0.001=force_cn / Decimal('980.665');"
    "quality_length_km~0.1=tenacity|Single-yarn breaking force from count and "
    "tenacity.~Breaking force in centinewtons is tenacity (cN/tex) times tex. Under 12 "
    "cN/tex the yarn is weak for weaving warp, 12-18 is the standard carded range, "
    "above 18 is combed or synthetic strength that can carry a lighter construction.",
)
