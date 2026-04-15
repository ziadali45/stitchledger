"""Supply calculator outcomes: exact metres, pieces and cents."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows(
    "fabric-booking-cover|booked_m,required_m,wastage_bp",
    "1100;1000;300|need_m=1030.00;cover_pct=106.80;shortfall_m=0.00;surplus_m=70.00;"
    "verdict=covered",
    "900;1000;300|need_m=1030.00;shortfall_m=130.00;verdict=short",
    "roll-count-for-order|required_m,roll_length_m,splice_loss_m",
    "1000;120;2|rolls=9;usable_m=118.00;bought_m=1080.00;remnant_m=64.00;verdict=multi_roll",
    "shade-lot-split|required_m,lots,wastage_bp",
    "1000;4;500|total_m=1050.00;per_lot_m=262.50;lots=4;verdict=multi_lot",
    "trim-reorder-quantity|daily_use,lead_days,safety_days,on_hand",
    "200;10;3;1500|cover_need=2600;order_quantity=1100;days_on_hand=7.50;verdict=reorder",
    "200;10;3;3000|order_quantity=0;verdict=stocked",
    "trim-pack-split|pieces,units_each,pack_size",
    "1000;6;500|units_needed=6000;packs=12;leftover_units=0;verdict=exact_packs",
    "1000;6;700|packs=9;units_bought=6300;leftover_units=300;verdict=leftover_packs",
    "spare-trim-allowance|garments,units_each,spare_bp",
    "1000;6;200|base_units=6000;total_units=6120;spare_units=120;verdict=spares_included",
    "fabric-price-per-usable-metre|price_per_m,nominal_width_cm,usable_width_cm",
    "3.00;150;144|effective_cents_per_m=313;width_loss_pct=4.00;verdict=width_loss",
    "gsm-cost-per-garment|gsm,consumption_m,width_cm,price_per_kg",
    "180;1.2;150;4.00|area_m2=1.8000;grams=324.00;cost_cents=130;verdict=light_fabric",
    "roll-weight-check|length_m,width_cm,gsm,declared_kg,tolerance_bp",
    "100;150;180;27.5;300|expected_kg=27.000;variance_pct=1.85;verdict=weight_matches",
    "100;150;180;24;300|variance_pct=-11.11;verdict=weight_mismatch",
    "inspection-sample-metres|rolls,roll_length_m,sample_bp",
    "40;120;1000|sampled_rolls=4;sample_m=480.00;sample_share_pct=10.00;"
    "verdict=sampled_inspection",
    "reservation-cover-days|reserved_m,daily_cut_m,days_to_cut",
    "900;150;7|need_m=1050.00;cover_days=6.00;shortfall_m=150.00;verdict=short",
    "supplier-lead-cover|on_hand_m,daily_use_m,lead_days",
    "2000;180;14|lead_need_m=2520.00;days_of_cover=11.11;shortfall_m=520.00;verdict=exposed",
    "fabric-ageing-writeoff|stock_m,price_per_m,age_months,writeoff_bp",
    "500;3.00;8;250|stock_value_cents=150000;writeoff_cents=30000;"
    "remaining_cents=120000;writeoff_pct=20.00;verdict=partly_written_off",
    "500;3.00;60;250|writeoff_pct=100.00;remaining_cents=0;verdict=fully_written_off",
    "label-serial-span|start_serial,labels,void_bp",
    "1001;950;200|gross_labels=970;end_serial=1970;void_labels=20;verdict=voids_expected",
    "thread-cone-requirement|garments,metres_each,cone_metres,wastage_bp",
    "1000;45;5000;500|need_m=47250.00;cones=10;leftover_m=2750.00;verdict=multi_cone",
    "elastic-cut-length|waist_cm,stretch_bp,garments",
    "80;2000;1000|cut_cm=64.00;total_m=640.00;verdict=low_stretch",
    "interlining-roll-requirement|pieces,panel_m2,wastage_bp,roll_width_cm,roll_length_m",
    "1000;0.25;400;100;100|area_m2=260.00;roll_area_m2=100.00;rolls=3;verdict=multi_roll",
    "lining-to-shell-ratio|shell_m,lining_m,shell_price,lining_price",
    "1.2;0.9;3.00;1.50|lining_ratio=0.7500;total_cost_cents=495;"
    "lining_share_pct=27.27;verdict=lining_heavy",
    "fabric-shrinkage-booking|required_m,shrinkage_bp",
    "1000;500|book_m=1052.63;extra_m=52.63;verdict=shrinkage_material",
    "width-loss-booking|required_m,nominal_width_cm,usable_width_cm",
    "1000;150;144|book_m=1041.67;extra_m=41.67;verdict=width_loss",
    "dye-lot-minimum-charge|metres,minimum_metres,price_per_m",
    "300;500;2.00|billed_m=500.00;cost_cents=100000;minimum_premium_cents=40000;"
    "verdict=minimum_binds",
    "trim-minimum-order|needed,minimum,pack_size",
    "1200;2000;500|packs=4;order_quantity=2000;surplus_units=800;verdict=minimum_binds",
    "carton-trim-weight|cartons,garments_per_carton,trim_grams_each",
    "40;50;30|per_carton_kg=1.500;total_trim_kg=60.000;verdict=trim_light",
    "roll-rack-capacity|rolls,roll_diameter_cm,rack_length_m",
    "25;25;3|rolls_per_row=12;rows_needed=3;spare_slots=11;verdict=multi_row",
    "supplier-split-order|total_m,first_share_bp,first_price,second_price",
    "1000;6000;2.80;3.20|first_m=600.00;second_m=400.00;total_cost_cents=296000;"
    "blended_cents_per_m=296;verdict=split_saves",
)

REFUSALS = refusal_rows(
    "roll-count-for-order|required_m=100;roll_length_m=50;splice_loss_m=50",
    "fabric-price-per-usable-metre|price_per_m=3.00;nominal_width_cm=140;usable_width_cm=150",
    "inspection-sample-metres|rolls=10;roll_length_m=100;sample_bp=0",
    "label-serial-span|start_serial=1;labels=10;void_bp=10000",
    "elastic-cut-length|waist_cm=80;stretch_bp=10000;garments=10",
    "fabric-shrinkage-booking|required_m=100;shrinkage_bp=10000",
    "width-loss-booking|required_m=100;nominal_width_cm=140;usable_width_cm=150",
    "roll-rack-capacity|rolls=5;roll_diameter_cm=400;rack_length_m=3",
    "fabric-booking-cover|booked_m=0;required_m=100",
)


@calc_cases(CASES, "production")
def test_supply_calculator_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_supply_calculator_refusals() -> None:
    pass
