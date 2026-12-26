"""Pattern-room arithmetic: darts, pleats, gathers and wearing ease.

The pattern is where fabric consumption is decided before a marker
exists. These calculators price the shaping choices a pattern maker
states on the tech pack: how much intake each dart carries, what a
pleat fold costs in cloth, how much extra width gathering consumes,
and whether wearing ease sits inside the block's stated band.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

PATTERN_MODEL_CALCS = model_rows(
    "production",
    "ease-allowance-check|body_cm garment_cm min_ease_cm max_ease_cm|body:positive,"
    "garment:positive,min_ease:decimal,max_ease:decimal|!2:out_of_range:max_ease_cm "
    "must not be below min_ease_cm:max_ease_cm:max_ease < min_ease;ease=garment - body;"
    "verdict='tight' if ease < min_ease else 'oversized' if ease > max_ease else "
    "'in_band'|=verdict|ease_cm~=ease;ease_pct_of_body~=ease * 100 / body;"
    "band_width_cm~=max_ease - min_ease|Wearing ease of a garment measurement against "
    "its stated band.",
    "sleeve-cap-ease|armhole_cm sleeve_cap_cm ease_target_cm=2.5|armhole:positive,"
    "sleeve_cap:positive,ease_target:decimal|cap_ease=sleeve_cap - armhole;"
    "verdict='cap_short' if cap_ease < 0 else 'cap_full' if cap_ease > ease_target * 2 "
    "else 'set_in'|=verdict|cap_ease_cm~=cap_ease;ease_over_target_cm~=cap_ease - "
    "ease_target;ease_pct_of_armhole~=cap_ease * 100 / armhole|Sleeve-cap ease over "
    "the armhole against the stated target.",
    "bra-cup-difference|bust_cm underbust_cm|bust:positive,underbust:positive|"
    "diff=bust - underbust|cup_full cup_standard diff >= 15|difference_cm~0.1=diff;"
    "cup_steps=int(diff // Decimal('2.5'))|Cup size from bust minus underbust "
    "circumference.",
    "pleat-fabric-allowance|finished_width_cm pleats:i pleat_depth_cm fabric_width_cm|"
    "panel_finished:positive,pleat_count:positive_int,pleat_depth:positive,"
    "fabric_width:positive|consumed=panel_finished + 2 * pleat_depth * pleat_count|"
    "exceeds_width within_width consumed > fabric_width|consumed_width_cm~=consumed;"
    "fold_cloth_cm~=consumed - panel_finished;width_use_pct~=consumed * 100 / "
    "fabric_width|Cloth width a pleated panel consumes against the fabric width.~Each "
    "pleat folds twice its depth of cloth under the face, so a panel that finishes "
    "narrow can still need a full fabric width, the verdict names whether one width "
    "carries the panel at all.",
    "collar-roll-allowance|neck_cm collar_stand_cm collar_fall_cm seam_allowance_cm=1|"
    "neck:positive,stand:positive,fall:positive,allowance:decimal|cut_length=neck + 2 "
    "* stand + 2 * allowance|fall_covers_stand stand_shows fall > stand|"
    "cut_length_cm~=cut_length;roll_allowance_cm~=2 * stand;fall_over_stand_cm~=fall - "
    "stand|Collar cloth length with stand, fall and roll allowance.~The collar rolls "
    "over the stand, so its cut length is the neck measure plus twice the stand height "
    "it folds over, understating the roll is why collars stand away from the neck in "
    "wear.",
    "hem-allowance-cost|hem_circumference_cm hem_depth_cm garments:i "
    "fabric_price_per_m:m|circumference:positive,hem_depth:positive,"
    "garment_count:positive_int,price_per_m:positive_int|hem_area_m2=circumference * 2 "
    "* hem_depth / 10000|deep_hem standard_hem hem_depth >= 5|"
    "hem_cloth_m2_per_garment~0.0001=hem_area_m2;order_hem_cloth_m2~=hem_area_m2 * "
    "garment_count;hem_cost_cents_per_garment=ceil(hem_area_m2 * price_per_m)|Cloth "
    "and cost turned up in hems across an order.~A deep hem on a wide skirt is real "
    "fabric: circumference times twice the depth for the double turn, priced per "
    "garment so the buyer sees what the hem specification costs the order.",
    "pocket-bag-consumption|pocket_width_cm pocket_depth_cm pockets:i "
    "seam_allowance_cm=1|pocket_width:positive,pocket_depth:positive,"
    "pocket_count:positive_int,allowance:decimal|cut_area=(pocket_width + 2 * "
    "allowance) * (pocket_depth + 2 * allowance) * 2|deep_pocket standard_pocket "
    "pocket_depth >= 18|cut_area_cm2_per_pocket~=cut_area;"
    "garment_pocketing_m2~0.0001=cut_area * pocket_count / 10000;"
    "allowance_area_cm2~=cut_area - pocket_width * pocket_depth * 2|Pocket-bag cloth "
    "per garment from width, depth and allowance.~Pocketing is bought as its own cloth "
    "and costed by area, the bag is two layers plus seam allowance on every edge, so "
    "the stated pocket size understates the cut size by the allowance frame.",
    "notch-spacing-plan|seam_length_cm notches:i min_spacing_cm=8|seam_length:positive,"
    "notch_count:positive_int,min_spacing:decimal|spacing=seam_length / (notch_count + "
    "1)|crowded guided spacing < min_spacing|notch_spacing_cm~=spacing;"
    "segments=notch_count + 1;spacing_over_minimum_cm~=spacing - min_spacing|Alignment "
    "notch spacing along a seam against the minimum.~Notches guide the machinist "
    "matching two plies, crowded notches tear the allowance and sparse ones let the "
    "seam drift, so the spacing is stated and checked against the pattern-room minimum.",
    "bra-band-stretch|band_length_cm underbust_cm stretch_bp:bp|band:positive,"
    "underbust:positive,stretch:integer|stretched=band * (1 + Decimal(stretch) / "
    "10000)|band_fits band_tight stretched >= underbust|stretched_cm~0.1=stretched;"
    "margin_cm~0.1=stretched - underbust|Band length at stated stretch against "
    "underbust measurement..",
    "bra-strap-pressure|strap_width_mm load_n|width:positive,load:positive|"
    "pressure=load / width|strap_comfortable strap_digs pressure <= Decimal('0.5')|"
    "pressure_n_per_mm~0.001=pressure|Shoulder strap pressure from load over strap "
    "width..",
    "underwire-fit|wire_length_cm cup_width_cm|wire:positive,cup:positive|-|"
    "wire_encases wire_short wire >= cup * Decimal('1.8')|length_ratio~0.001=wire / "
    "cup|Underwire length against cup width for encasement..",
    "lace-panel-consumption|lace_width_cm panel_width_cm repeats:i|lace:positive,"
    "panel:positive,repeats:positive_int|used=lace * repeats|lace_fits lace_overflows "
    "used <= panel|used_cm~0.1=used;margin_cm~0.1=panel - used|Lace repeats across the "
    "panel width with margin stated..",
    "brief-elastic-tension|elastic_length_cm waist_cm recovery_bp:bp|elastic:positive,"
    "waist:positive,recovery:integer|extended=elastic * (1 + Decimal(recovery) / "
    "10000)|elastic_holds elastic_slips extended >= waist|extended_cm~0.1=extended;"
    "extension_pct=pct(waist - elastic, elastic)|Waist elastic extension at recovery "
    "against waist measurement..",
    "hook-eye-adjustment|hook_rows:i adjustment_cm|rows:positive_int,step:positive|"
    "total=step * (rows - 1)|adjustment_wide adjustment_standard total >= 4|"
    "range_cm~0.1=total;positions=rows|Band adjustment range from hook rows and step "
    "size..",
    "moulded-cup-depth|mould_depth_cm cup_depth_cm|mould:positive,cup:positive|-|"
    "mould_matches mould_off abs(mould - cup) <= Decimal('0.5')|"
    "depth_margin_cm~0.01=mould - cup|Moulded cup depth against the graded cup depth..",
    "dart-intake-distribution|hip_cm waist_cm darts:i|hip:positive,waist:positive,"
    "dart_count:positive_int|intake=hip - waist;!2:out_of_range:hip_cm must exceed "
    "waist_cm for dart intake:hip_cm:intake <= 0;per_dart=intake / dart_count|"
    "split_darts balanced per_dart > 4|intake_cm~=intake;per_dart_cm~=per_dart;"
    "dart_point_allowance_cm~=per_dart / 2|Hip-to-waist intake shared across the "
    "stated darts.~One deep dart distorts the cloth around its point, pattern rooms "
    "split intake so no single dart carries more than about four centimetres, and the "
    "per-dart figure is that decision in numbers.",
    "gather-ratio-consumption|finished_width_cm gather_ratio seam_allowance_cm=1.5 "
    "panels:i=1|gather_finished:positive,gather_ratio:positive,allowance:decimal,"
    "panel_count:positive_int|!2:out_of_range:gather_ratio below 1 is easing, not "
    "gathering:gather_ratio:gather_ratio < 1;cut_width=gather_finished * gather_ratio "
    "+ 2 * allowance|full_gather soft_gather gather_ratio >= 2|cut_width_cm~=cut_width;"
    "total_cut_cm~=cut_width * panel_count;fullness_cloth_cm~=gather_finished * "
    "(gather_ratio - 1) * panel_count|Cut width for a gathered panel at a stated "
    "fullness ratio.~Gathering pulls a wide cut down to the finished width, the ratio "
    "is the fullness the buyer sees, and the seam allowance is added per panel edge "
    "before the cloth is costed, not after.",
    "waistband-stretch-fit|waist_cm band_rest_cm stretch_bp:bp|waist:positive,"
    "band_rest:positive,stretch_limit:bp_frac|!2:out_of_range:band_rest_cm must be "
    "below waist_cm to grip:band_rest_cm:band_rest >= waist;working_stretch=(waist - "
    "band_rest) / band_rest|overstretched grips working_stretch > stretch_limit|"
    "working_stretch_pct~=working_stretch * 100;stretch_headroom_pct~=(stretch_limit - "
    "working_stretch) * 100;negative_ease_cm~=waist - band_rest|Elastic waistband rest "
    "length stretched to the waist measure.~The band is cut shorter than the waist and "
    "stretches to fit, the working stretch must stay inside the elastic's stated "
    "recovery range or the waistband grows loose within a few wears.",
    "placket-overlap-plan|placket_length_cm overlap_cm buttons:i button_diameter_mm|"
    "placket_length:positive,overlap:positive,button_count:positive_int,"
    "button_diameter:positive|!2:out_of_range:buttons must be at least 2 to space a "
    "placket:buttons:button_count < 2;spacing=placket_length / (button_count - 1);"
    "cover_margin=overlap * 10 - button_diameter|gapes covered cover_margin < 5|"
    "button_spacing_cm~=spacing;cover_margin_mm~=cover_margin;"
    "holes_per_metre~=Decimal(button_count) * 100 / placket_length|Button spacing and "
    "overlap cover along a placket.~Buttons share the placket length between first and "
    "last hole, the overlap must cover the button diameter with cloth to spare or the "
    "placket gapes between buttons under strain.",
    "grade-rule-stack|base_cm grade_increment_cm sizes:i size_step:i=1|"
    "base_measure:positive,increment:decimal,size_count:positive_int,size_step:integer|"
    "!2:out_of_range:size_step must land inside the size range:size_step:size_step >= "
    "size_count;graded=base_measure + increment * size_step|extreme_size core_size "
    "size_step in (0, size_count - 1)|graded_cm~=graded;smallest_cm~=base_measure;"
    "largest_cm~=base_measure + increment * (size_count - 1);"
    "total_spread_cm~=increment * (size_count - 1)|Measurement at a graded size from "
    "the base and increment.~Grading moves each point of measure by a stated increment "
    "per size, the stack from the smallest to the largest size is where a small "
    "increment error becomes a fit failure at the extremes.",
)

MATERNITY_PATTERN_CALCS = model_rows(
    "production",
    "tactile-label-size|label_height_mm required_height_mm|a:positive,b:positive|-|"
    "label_legible label_small a>=b|margin_mm~0.01=a - b|Tactile label height against "
    "the legibility requirement.",
    "nursing-access-opening|opening_cm required_opening_cm|a:decimal,b:positive|-|"
    "access_held access_tight a>=b|margin_cm~0.1=a - b|Nursing access opening against "
    "the functional requirement.",
    "maternity-support-band|support_band_cm bust_cm|a:positive,b:positive|-|"
    "support_wide support_narrow a>=5|band_share_pct=pct(a, b)|Under-bust support band "
    "width relative to bust measurement.",
    "plus-size-armhole|armhole_depth_cm bust_cm|a:positive,b:positive|-|armhole_deep "
    "armhole_standard a>=b/4|armhole_share_pct=pct(a, b)|Armhole depth proportion of "
    "bust for plus sizes.",
    "plus-size-rise-proportion|rise_cm inseam_cm|a:positive,b:positive|-|rise_high "
    "rise_standard a>=b/3|rise_share_pct=pct(a, b)|Front rise proportion of inseam for "
    "seated comfort.",
    "plus-size-neckline|neck_width_cm shoulder_cm|a:positive,b:positive|-|neck_wide "
    "neck_standard a>b/3|neck_share_pct=pct(a, b)|Neck width proportion of shoulder "
    "for plus-size grading.",
    "maternity-waistband-stretch|bump_circumference_cm waistband_cm stretch_bp:bp|"
    "bump:positive,band:positive,stretch:integer|capacity=band * (1 + Decimal(stretch) "
    "/ 10000)|waistband_accommodates waistband_tight capacity >= bump|"
    "capacity_cm~0.1=capacity;margin_cm~0.1=capacity - bump|Waistband stretch capacity "
    "against bump circumference..",
    "maternity-panel-growth|panel_length_cm growth_allowance_cm|panel:positive,"
    "growth:decimal|-|growth_covered growth_short growth >= 10|"
    "extended_length_cm~0.1=panel + growth;growth_share_pct=pct(growth, panel)|Front "
    "panel length with growth allowance over the term..",
    "adaptive-magnetic-closure|magnet_count:i closure_force_n required_force_n|"
    "magnets:positive_int,force:positive,required:positive|total=force * magnets|"
    "closure_secure closure_weak total >= required|total_force_n~0.1=total;"
    "margin_n~0.1=total - required|Magnetic closure holding force against the security "
    "requirement..",
    "adaptive-seated-fit|seated_waist_cm standing_waist_cm|seated:positive,"
    "standing:positive|-|seated_ease_needed seated_ease_standard seated > standing + 2|"
    "expansion_cm~0.1=seated - standing;expansion_pct=pct(seated - standing, standing)|"
    "Seated waist expansion the pattern must accommodate..",
    "adaptive-back-opening|back_opening_cm garment_length_cm|opening:decimal,"
    "length:positive|share=pct(opening, length)|opening_full opening_partial share >= "
    "60|opening_share_pct=share|Back opening share of garment length for assisted "
    "dressing..",
    "plus-size-bust-grading|base_bust_cm grade_step_cm sizes:i|base:positive,"
    "step:positive,sizes:positive_int|largest=base + step * (sizes - 1)|grade_wide "
    "grade_standard largest - base >= 30|largest_bust_cm~0.1=largest;"
    "range_cm~0.1=largest - base|Bust measurement range across the plus-size grade..",
    "plus-size-dart-distribution|dart_intake_cm waist_hip_difference_cm|dart:decimal,"
    "difference:positive|share=pct(dart, difference)|dart_heavy dart_balanced share > "
    "60|dart_share_pct=share;remaining_ease_cm~0.1=difference - dart|Dart intake share "
    "of the waist-to-hip difference..",
    "plus-size-sleeve-ease|sleeve_bicep_cm arm_circumference_cm ease_cm|"
    "sleeve:positive,arm:positive,ease:decimal|actual=sleeve - arm|sleeve_ease_held "
    "sleeve_tight actual >= ease|actual_ease_cm~0.1=actual;margin_cm~0.1=actual - ease|"
    "Sleeve bicep ease over arm circumference..",
    "plus-size-hem-sweep|hem_sweep_cm hip_cm|hem:positive,hip:positive|-|hem_flared "
    "hem_straight hem > hip|flare_cm~0.1=hem - hip;flare_pct=pct(hem - hip, hip)|Hem "
    "sweep flare beyond hip circumference..",
    "plus-size-panel-layout|fabric_width_cm panel_width_cm panels:i|fabric:positive,"
    "panel:positive,panels:positive_int|used=panel * panels|layout_fits "
    "layout_overflows used <= fabric|used_cm~0.1=used;waste_cm~0.1=fabric - used|"
    "Pattern panels across fabric width for plus-size cutting..",
)
