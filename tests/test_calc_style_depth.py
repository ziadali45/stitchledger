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


MORE_CASES = calc_rows( "sample-round-burden|rounds_per_style,sample_cost_cents,heavy_rounds",
    "1,2,4,3;15000;3|styles=4;total_sample_rounds=10;mean_rounds_per_style=2.50;"
    "heavy_round_styles=1;heavy_round_share_pct=25.00;first_pass_styles=1;"
    "sample_cost_total_cents=150000;verdict=sample_burden_heavy",
    "1,1,2;15000;3|mean_rounds_per_style=1.33;heavy_round_styles=0;"
    "verdict=sample_burden_light",
    "fit-comment-closure-load|open_comments,critical_comments",
    "5,3,0,2;2,0,0,1|styles=4;total_open_comments=10;total_critical_comments=3;"
    "critical_share_pct=30.00;styles_with_critical=2;mean_open_per_style=2.50;"
    "largest_open_load=5;verdict=fit_critical_heavy",
    "2,1;0,0|total_open_comments=3;critical_share_pct=0.00;"
    "verdict=fit_comments_clear",
    "techpack-completeness-score|section_weights,present_flags",
    "30,25,20,15,10;1,1,0,1,0|sections=5;total_section_weight=100;"
    "present_section_weight=70;missing_section_weight=30;missing_sections=2;"
    "completeness_score_pct=70.00;verdict=techpack_incomplete",
    "30,25,20,15,10;1,1,1,1,1|completeness_score_pct=100.00;"
    "missing_sections=0;verdict=techpack_complete",
    "style-smv-spread|style_smv",
    "8,12,16,40|styles=4;mean_smv=19.0000;median_smv=14.0000;"
    "smallest_smv=8.0000;largest_smv=40.0000;styles_over_double_median=1;"
    "heavy_style_share_pct=25.00;verdict=style_smv_spread_wide",
    "10,12,14|mean_smv=12.0000;median_smv=12.0000;styles_over_double_median=0;"
    "verdict=style_smv_spread_even",
    "style-target-headroom|estimated_costs_cents,target_costs_cents",
    "400,500,300;450,450,350|styles=3;total_estimated_cents=1200;"
    "total_target_cents=1250;headroom_cents=50;styles_over_target=1;"
    "total_overrun_cents=50;worst_overrun_pct=11.11;verdict=style_target_overrun",
    "300,300;450,450|headroom_cents=300;styles_over_target=0;"
    "worst_overrun_pct=0;verdict=style_target_covered",
)

MORE_REFUSALS = refusal_rows(
    "sample-round-burden|rounds_per_style=1,2;sample_cost_cents=0",
    "fit-comment-closure-load|open_comments=2,1;critical_comments=3,0",
    "techpack-completeness-score|section_weights=30,25;present_flags=1,2",
    "style-smv-spread|style_smv=8,0,16",
    "style-target-headroom|estimated_costs_cents=400,500;target_costs_cents=450"
    "|length_mismatch",
)


@calc_cases(MORE_CASES, group="production")
def test_style_depth_more_cases() -> None:
    pass


@calc_refusals(MORE_REFUSALS)
def test_style_depth_more_refusals() -> None:
    pass


LATER_CASES = calc_rows(
    "consumption-variance-ladder|planned_consumption,actual_consumption,tolerance_bp",
    "1.20,0.50,2.00;1.32,0.50,2.10;500|bom_lines=3;"
    "total_planned_consumption=3.7000;total_actual_consumption=3.9200;"
    "total_variance_pct=5.95;worst_line_variance_pct=10.00;"
    "lines_over_tolerance=1;lines_under_plan=0;verdict=consumption_overrun",
    "1,1;0.98,1;500|total_variance_pct=-1.00;lines_over_tolerance=0;"
    "lines_under_plan=1;verdict=consumption_within",
    "trim-line-load|trim_lines_per_style,max_trim_lines",
    "4,7,12,6;8|styles=4;total_trim_lines=29;mean_trim_lines=7.25;"
    "largest_trim_load=12;styles_over_ceiling=1;over_ceiling_share_pct=25.00;"
    "verdict=trim_load_heavy",
    "3,4,5;8|styles_over_ceiling=0;verdict=trim_load_light",
    "barcode-coverage-ladder|skus_per_style,barcoded_per_style",
    "12,8,20;12,6,15|styles=3;total_skus=40;barcoded_skus=33;"
    "missing_barcodes=7;barcode_coverage_pct=82.50;fully_covered_styles=1;"
    "styles_with_gaps=2;verdict=barcode_gaps",
    "10,10;10,10|barcode_coverage_pct=100.00;missing_barcodes=0;"
    "verdict=barcode_complete",
    "sku-depth-profile|units_per_sku,min_sku_depth",
    "100,250,40,60,500;80|skus=5;total_units=950;mean_sku_depth=190.00;"
    "shallow_skus=2;shallow_units=100;shallow_unit_share_pct=10.53;"
    "deepest_sku_units=500;verdict=sku_depth_shallow_heavy",
    "100,200;80|shallow_skus=0;shallow_unit_share_pct=0.00;"
    "verdict=sku_depth_deep",
    "style-development-ageing|days_in_development,stage_limit_days",
    "20,45,90,130;60|styles=4;mean_development_days=71.25;oldest_style_days=130;"
    "styles_over_limit=2;over_limit_share_pct=50.00;total_style_days=285;"
    "verdict=development_stale",
    "10,20,30;60|styles_over_limit=0;verdict=development_fresh",
)

LATER_REFUSALS = refusal_rows(
    "consumption-variance-ladder|planned_consumption=1.20,0.50;"
    "actual_consumption=1.32|length_mismatch",
    "trim-line-load|trim_lines_per_style=4,7;max_trim_lines=0",
    "barcode-coverage-ladder|skus_per_style=12,8;barcoded_per_style=12,9",
    "sku-depth-profile|units_per_sku=100,250;min_sku_depth=0",
    "style-development-ageing|days_in_development=20,45;stage_limit_days=0",
)


@calc_cases(LATER_CASES, group="production")
def test_style_depth_later_cases() -> None:
    pass


@calc_refusals(LATER_REFUSALS)
def test_style_depth_later_refusals() -> None:
    pass
