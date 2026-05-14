"""Style depth outcomes: exact BOM, bulletin and grade ladders."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows( "bom-line-cost-ladder|line_costs_cents,target_cost_cents",
    "240,60,30,20;450|bom_lines=4;material_cost_cents=350;target_cost_cents=450;"
    "headroom_cents=100;material_share_of_target_pct=77.78;"
    "largest_line_cost_cents=240;largest_line_share_pct=68.57;"
    "mean_line_cost_cents=88;verdict=bom_cost_tight",
    "100,50;450|material_cost_cents=150;material_share_of_target_pct=33.33;"
    "verdict=bom_cost_light",
    "bom-wastage-load|consumptions,wastage_bp",
    "1.20,0.50,2.00;800,500,300|bom_lines=3;net_consumption=3.7000;"
    "gross_consumption=3.8810;wastage_quantity=0.1810;weighted_wastage_bp=489;"
    "highest_wastage_bp=800;verdict=bom_wastage_material",
    "1,1;100,100|net_consumption=2.0000;gross_consumption=2.0200;"
    "weighted_wastage_bp=100;verdict=bom_wastage_light",
    "operation-bulletin-balance|operation_smv,header_smv",
    "2.5,4,3,3;12.5|operations=4;bulletin_smv=12.5000;header_smv=12.5000;"
    "smv_difference=0.0000;smv_difference_pct=0.00;longest_operation_smv=4.0000;"
    "longest_operation_share_pct=32.00;mean_operation_smv=3.1250;"
    "verdict=bulletin_balanced",
    "2,3;10|bulletin_smv=5.0000;smv_difference=-5.0000;"
    "smv_difference_pct=-50.00;verdict=bulletin_under_header",
    "grade-step-consistency|grade_steps,tolerance",
    "2,2.5,2,3;0.4|steps=4;mean_grade_step=2.3750;smallest_step=2.0000;"
    "largest_step=3.0000;step_range=1.0000;largest_deviation=0.6250;"
    "steps_outside_tolerance=1;verdict=grade_step_uneven",
    "2,2,2,2;0.4|mean_grade_step=2.0000;largest_deviation=0.0000;"
    "steps_outside_tolerance=0;verdict=grade_step_even",
    "size-measurement-ladder|measurements,expected_step",
    "88,92,96,101;4|sizes=4;smallest_measurement=88.0000;"
    "largest_measurement=101.0000;mean_increment=4.3333;"
    "smallest_increment=4.0000;largest_increment=5.0000;non_climbing_rungs=0;"
    "largest_step_deviation=1.0000;verdict=measurement_ladder_regular",
    "88,92,92,100;4|non_climbing_rungs=1;smallest_increment=0.0000;"
    "verdict=measurement_ladder_broken",
)

REFUSALS = refusal_rows(
    "bom-line-cost-ladder|line_costs_cents=240,60;target_cost_cents=0",
    "bom-wastage-load|consumptions=1.20,0.50;wastage_bp=800|length_mismatch",
    "operation-bulletin-balance|operation_smv=2.5,4;header_smv=0",
    "grade-step-consistency|grade_steps=2,2.5;tolerance=0",
    "size-measurement-ladder|measurements=88;expected_step=4",
)


@calc_cases(CASES, group="production")
def test_style_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_style_depth_refusals() -> None:
    pass
