"""Supply arithmetic: fabric booking, shade lots and trim ordering.

Buying is where garment margin is won or lost before a stitch is
sewn: booked metres against wastage-loaded need, rolls against
splice loss, shade lots split so one lot never straddles two
orders, trim packs and minimum orders rounded the way suppliers
actually sell them. Each model states its inputs and answers in
exact Decimal metres, pieces or cents.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

SUPPLY_MODEL_CALCS = model_rows("production",
    "fabric-booking-cover|booked_m required_m wastage_bp:bp=0|booked:positive,"
    "required:positive,wastage:bp_frac|need=required * (1 + wastage);cover=booked / "
    "need|covered short booked >= need|need_m~=need;cover_pct=pct(booked, need);"
    "shortfall_m~=max(need - booked, Decimal(0));surplus_m~=max(booked - need, "
    "Decimal(0))|Booked fabric metres against wastage-loaded order need.~Cover is "
    "measured against need including wastage, so a booking equal to bare consumption "
    "is already short.",
    "roll-count-for-order|required_m roll_length_m splice_loss_m=0|required:positive,"
    "roll:positive,splice:decimal|!2:out_of_range:splice loss must leave a usable "
    "roll::splice >= roll;usable=roll - splice;rolls=ceil(required / usable)|"
    "single_roll multi_roll rolls == 1|rolls=rolls;usable_m~=usable;"
    "bought_m~=Decimal(rolls) * roll;remnant_m~=Decimal(rolls) * roll - Decimal(rolls "
    "- 1) * splice - required|Rolls to buy for an order after splice loss between "
    "rolls.~Each join between rolls consumes the splice loss, so usable length per "
    "roll is what the order can actually cut.",
    "shade-lot-split|required_m lots:i wastage_bp:bp=0|required:positive,"
    "lot_count:positive_int,wastage:bp_frac|total=required * (1 + wastage);"
    "per_lot=total / lot_count|single_lot multi_lot lot_count == 1|total_m~=total;"
    "per_lot_m~=per_lot;lots=lot_count|Wastage-loaded metres split evenly across shade "
    "lots.~Splitting the booking across lots up front keeps one shade lot from "
    "straddling two orders at cutting.",
    "trim-reorder-quantity|daily_use:i lead_days:i safety_days:i on_hand:i|"
    "daily:positive_int,lead:positive_int,safety:integer,stock:integer|need=daily * "
    "(lead + safety);order=max(need - stock, 0)|reorder stocked order > 0|"
    "cover_need=need;order_quantity=order;days_on_hand~=Decimal(stock) / daily|Trim "
    "pieces to reorder for lead time plus safety cover.~The order covers lead and "
    "safety days of use; stock already on hand comes off before anything is bought.",
    "trim-pack-split|pieces:i units_each:i pack_size:i|garments:positive_int,"
    "each:positive_int,pack:positive_int|units=garments * each;"
    "packs=ceil(Decimal(units) / pack);leftover=packs * pack - units|exact_packs "
    "leftover_packs leftover == 0|units_needed=units;packs=packs;units_bought=packs * "
    "pack;leftover_units=leftover|Trim packs to buy for a garment quantity, leftover "
    "stated.~Suppliers sell whole packs; the leftover is named so it can be booked "
    "back to trim stock instead of vanishing.",
    "spare-trim-allowance|garments:i units_each:i spare_bp:bp|garments:positive_int,"
    "each:positive_int,spare:bp_frac|base=garments * each;total=ceil(Decimal(base) * "
    "(1 + spare))|spares_included no_spares spare > 0|base_units=base;"
    "total_units=total;spare_units=total - base|Trim units including a spare allowance "
    "for loss and rejects.~Spares round up to whole units: a fraction of a button "
    "covers no garment.",
    "fabric-price-per-usable-metre|price_per_m:m nominal_width_cm usable_width_cm|"
    "price_cents:positive_int,nominal:positive,usable:positive|!2:out_of_range:usable "
    "width cannot exceed nominal width::usable > nominal;"
    "effective=Decimal(price_cents) * nominal / usable|width_loss width_full usable < "
    "nominal|effective_cents_per_m=ceil(effective);width_loss_pct=pct(nominal - usable,"
    " nominal)|Fabric price restated per usable metre after width loss.~Selvedge and "
    "damaged edges are paid for but never cut; the usable-metre price is the one "
    "costing should carry.",
    "gsm-cost-per-garment|gsm consumption_m width_cm price_per_kg:m|gsm:positive,"
    "consumption:positive,width:positive,price_cents:positive_int|area=consumption * "
    "width / 100;grams=gsm * area;cost=Decimal(price_cents) * grams / 1000|"
    "heavy_fabric light_fabric gsm >= 250|area_m2~0.0001=area;grams~;"
    "cost_cents=ceil(cost)|Fabric cost per garment from GSM, consumption and kilo "
    "price.~Kilo-priced fabric costs by weight: area times GSM gives grams per garment "
    "before any price is applied.",
    "roll-weight-check|length_m width_cm gsm declared_kg tolerance_bp:bp=300|"
    "length:positive,width:positive,gsm:positive,declared:positive,tolerance:bp_frac|"
    "expected=length * width / 100 * gsm / 1000;variance=declared - expected|"
    "weight_matches weight_mismatch abs(variance) <= expected * tolerance|"
    "expected_kg~0.001=expected;declared_kg~0.001=declared;variance_pct=pct(variance, "
    "expected)|Declared roll weight against length, width and GSM.~A roll whose ticket "
    "weight disagrees with its dimensions is short, mislabelled or the wrong fabric; "
    "all three stop cutting.",
    "inspection-sample-metres|rolls:i roll_length_m sample_bp:bp|"
    "roll_count:positive_int,length:positive,sample:bp_frac|!2:out_of_range:sample "
    "share must be positive::sample == 0;sampled=ceil(Decimal(roll_count) * sample);"
    "metres=Decimal(sampled) * length|full_inspection sampled_inspection sampled >= "
    "roll_count|sampled_rolls=sampled;sample_m~=metres;"
    "sample_share_pct=pct(Decimal(sampled), Decimal(roll_count))|Rolls and metres to "
    "inspect at a stated sample share.~The sample rounds up to whole rolls: inspecting "
    "part of a roll scores nothing the four-point system recognises.",
    "reservation-cover-days|reserved_m daily_cut_m days_to_cut:i|reserved:positive,"
    "daily:positive,days:positive_int|need=daily * days;cover=reserved / daily|covered "
    "short reserved >= need|need_m~=need;cover_days~=cover;shortfall_m~=max(need - "
    "reserved, Decimal(0))|Reserved metres against cutting demand until the cut "
    "date.~A reservation that runs out before the cut date is a shortage found while "
    "there is still time to rebook.",
    "supplier-lead-cover|on_hand_m daily_use_m lead_days:i|on_hand:positive,"
    "daily:positive,lead:positive_int|need=daily * lead;days=on_hand / daily|covered "
    "exposed on_hand >= need|lead_need_m~=need;days_of_cover~=days;"
    "shortfall_m~=max(need - on_hand, Decimal(0))|Stock on hand against supplier "
    "lead-time consumption.~If cover days fall inside the lead time, the next delivery "
    "arrives after the store empties.",
    "fabric-ageing-writeoff|stock_m price_per_m:m age_months:i writeoff_bp:bp|"
    "stock:positive,price_cents:positive_int,months:positive_int,rate:bp_frac|"
    "factor=min(Decimal(1), rate * months);value=stock * price_cents;writeoff=value * "
    "factor|fully_written_off partly_written_off factor >= 1|"
    "stock_value_cents=ceil(value);writeoff_cents=ceil(writeoff);"
    "remaining_cents=floor(value - writeoff);writeoff_pct=pct(writeoff, value)|Ageing "
    "fabric stock written off at a monthly rate, capped.~Write-off accrues per month "
    "in store and never exceeds the stock value itself.",
    "label-serial-span|start_serial:i labels:i void_bp:bp=0|start:positive_int,"
    "needed:positive_int,void:bp_frac|!2:out_of_range:void share must stay below 100 "
    "percent::void >= 1;gross=ceil(Decimal(needed) / (1 - void))|voids_expected "
    "no_voids void > 0|gross_labels=gross;end_serial=start + gross - 1;"
    "void_labels=gross - needed|Label serial span to allocate including expected "
    "voids.~Serials are allocated gross of voids so the span never runs out mid-batch "
    "and overlaps the next allocation.",
    "thread-cone-requirement|garments:i metres_each cone_metres wastage_bp:bp=0|"
    "garments:positive_int,each:positive,cone:positive,wastage:bp_frac|"
    "need=Decimal(garments) * each * (1 + wastage);cones=ceil(need / cone)|single_cone "
    "multi_cone cones == 1|need_m~=need;cones=cones;leftover_m~=Decimal(cones) * cone "
    "- need|Thread cones for an order at stated metres per garment.~Thread is bought "
    "by the cone; leftover metres stay on the last cone and are stated, not rounded "
    "away.",
    "elastic-cut-length|waist_cm stretch_bp:bp garments:i|waist:positive,"
    "stretch:bp_frac,garments:positive_int|!2:out_of_range:stretch must stay below 100 "
    "percent::stretch >= 1;cut=waist * (1 - stretch);total_m=cut * garments / 100|"
    "high_stretch low_stretch stretch > Decimal('0.25')|cut_cm~=cut;total_m~|Elastic "
    "cut length from waist size and stretch share.~Elastic is cut short of the waist "
    "by its stretch; cutting to waist size gives a garment that falls down.",
    "interlining-roll-requirement|pieces:i panel_m2 wastage_bp:bp roll_width_cm "
    "roll_length_m|pieces:positive_int,panel:positive,wastage:bp_frac,width:positive,"
    "length:positive|area=Decimal(pieces) * panel * (1 + wastage);roll_area=width / "
    "100 * length;rolls=ceil(area / roll_area)|single_roll multi_roll rolls == 1|"
    "area_m2~=area;roll_area_m2~=roll_area;rolls=rolls|Interlining rolls from panel "
    "area, wastage and roll size.~Fusing panels consume area, not length: the roll is "
    "divided by square metres before rolls are counted.",
    "lining-to-shell-ratio|shell_m lining_m shell_price:m lining_price:m|"
    "shell:positive,lining:positive,shell_cents:positive_int,lining_cents:positive_int|"
    "shell_cost=shell * shell_cents;lining_cost=lining * lining_cents;total=shell_cost "
    "+ lining_cost|lining_heavy lining_light lining_cost > shell_cost / 4|"
    "lining_ratio~0.0001=lining / shell;total_cost_cents=ceil(total);"
    "lining_share_pct=pct(lining_cost, total)|Lining cost share against shell fabric "
    "for one garment set.~Lining looks cheap per metre until its share of total fabric "
    "cost is stated beside the shell.",
    "fabric-shrinkage-booking|required_m shrinkage_bp:bp|required:positive,"
    "shrinkage:bp_frac|!2:out_of_range:shrinkage must stay below 100 "
    "percent::shrinkage >= 1;book=required / (1 - shrinkage)|shrinkage_material "
    "shrinkage_minor shrinkage > Decimal('0.03')|book_m~=book;extra_m~=book - required|"
    "Metres to book so shrinkage still leaves the required length.~Shrinkage divides, "
    "not multiplies: booking required plus the shrinkage share still lands short after "
    "washing.",
    "width-loss-booking|required_m nominal_width_cm usable_width_cm|required:positive,"
    "nominal:positive,usable:positive|!2:out_of_range:usable width cannot exceed "
    "nominal width::usable > nominal;book=required * nominal / usable|width_loss "
    "width_full usable < nominal|book_m~=book;extra_m~=book - required|Metres to book "
    "when usable width is narrower than nominal.~Narrower usable width stretches every "
    "lay, so booked length grows by the width ratio.",
    "dye-lot-minimum-charge|metres minimum_metres price_per_m:m|metres:positive,"
    "minimum:positive,price_cents:positive_int|billed=max(metres, minimum);cost=billed "
    "* price_cents|minimum_binds standard metres < minimum|billed_m~=billed;"
    "cost_cents=ceil(cost);minimum_premium_cents=ceil((billed - metres) * price_cents)|"
    "Dye-lot cost when a minimum metre charge binds.~Small lots pay for the minimum; "
    "the premium over actual metres is the price of dyeing small.",
    "trim-minimum-order|needed:i minimum:i pack_size:i|needed:positive_int,"
    "minimum:positive_int,pack:positive_int|order=max(needed, minimum);"
    "packs=ceil(Decimal(order) / pack);quantity=packs * pack|minimum_binds standard "
    "needed < minimum|packs=packs;order_quantity=quantity;surplus_units=quantity - "
    "needed|Trim order quantity under a minimum and whole packs.~The minimum binds "
    "first, then packs round up; surplus is what the next order inherits.",
    "carton-trim-weight|cartons:i garments_per_carton:i trim_grams_each|"
    "carton_count:positive_int,per_carton:positive_int,grams:positive|"
    "per_carton_kg=Decimal(per_carton) * grams / 1000;total_kg=Decimal(carton_count) * "
    "per_carton_kg|trim_heavy trim_light per_carton_kg > 2|per_carton_kg~0.001;"
    "total_trim_kg~0.001=total_kg|Trim weight per carton and across a "
    "shipment.~Buttons, zips and labels are freight too; their carton weight belongs "
    "in the packing list, not in a surprise.",
    "roll-rack-capacity|rolls:i roll_diameter_cm rack_length_m|roll_count:positive_int,"
    "diameter:positive,rack:positive|per_row=floor(rack * 100 / diameter);"
    "!2:out_of_range:rack cannot hold one roll::per_row < 1;"
    "rows=ceil(Decimal(roll_count) / per_row)|single_row multi_row rows == 1|"
    "rolls_per_row=per_row;rows_needed=rows;spare_slots=rows * per_row - roll_count|"
    "Rack rows needed for rolls of a stated diameter.~Rolls rack by diameter, not by "
    "length: a fat roll eats the slots two slim rolls would share.",
    "supplier-split-order|total_m first_share_bp:bp first_price:m second_price:m|"
    "total:positive,share:bp_frac,first_cents:positive_int,second_cents:positive_int|"
    "first_m=total * share;second_m=total - first_m;cost=first_m * first_cents + "
    "second_m * second_cents|split_saves split_costs first_cents < second_cents|"
    "first_m~;second_m~;total_cost_cents=ceil(cost);blended_cents_per_m=ceil(cost / "
    "total)|Fabric order split between two suppliers at different prices.~The blended "
    "metre price is what costing carries; neither supplier's headline price describes "
    "the split.",
)
