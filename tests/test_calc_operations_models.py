"""Exact outcomes for operations-model calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

OPERATIONS_CASES = calc_rows(
    "bundle-flow-time|stage_minutes,stations,bundles",
    "30,45,20;2,3,1;40|stages=3;bottleneck_stage_index=2;bottleneck_cycle_minutes=20.0000;"
    "first_bundle_minutes=95.00;makespan_minutes=875.00;throughput_bundles_per_hour=3.00;"
    "verdict=flow_balanced",
    "10,90,10;1,1,1;10|verdict=stage_imbalanced",
    "sewing-line-ramp-plan|target_daily_pieces,start_efficiency_bp,daily_gain_bp,days",
    "1200;5500;600;10|cumulative_pieces=8700;steady_target_pieces=12000;ramp_loss_pieces=3301;"
    "average_efficiency_pct=72.49;final_efficiency_pct=92.92;target_reached_day=0;"
    "verdict=still_ramping",
    "1200;5500;2000;10|verdict=ramp_complete;target_reached_day=5",
    "press-capacity-plan|pieces,cycle_seconds,stations,efficiency_bp",
    "9000;24;6;8500|pieces_per_hour=765.00;required_hours=11.7647;shifts=2;capacity_pieces=12240;"
    "shift_utilisation_pct=73.53;verdict=press_overtime",
    "5000;24;6;8500|shifts=1;verdict=press_within_shift",
    "finishing-line-balance|operation_minutes,operators,target_pitch_minutes",
    "1.2,0.8,2.4,0.6;2,1,3,1;0.75|operations=4;total_operators=7;labour_minutes_per_piece=5.0000;"
    "bottleneck_operation_index=1;bottleneck_pitch_minutes=0.8000;overloaded_operations=1,2;"
    "pieces_per_hour_at_bottleneck=75.00;verdict=finishing_overloaded",
    "1.2,0.8,2.4,0.6;2,2,4,1;0.75|verdict=finishing_balanced;overloaded_operations=",
    "dye-machine-scheduling|cycle_minutes,machines",
    "240,180,300,150,210;2|batches=5;makespan_minutes=600.00;makespan_hours=10.0000;"
    "average_completion_minutes=378.00;machine_utilisation_pct=90.00;verdict=dyehouse_balanced",
    "240,180,300,150,210;1|makespan_minutes=1080.00;machine_utilisation_pct=100.00",
    "wash-machine-load-factor|load_kg,capacity_kg,cycle_minutes",
    "180,150,90,200;200;75|loads=4;total_kg=620.00;average_load_kg=155.00;"
    "average_load_factor_pct=77.50;underloaded_loads=1;machine_hours=5.0000;"
    "kg_per_machine_hour=124.00;verdict=wash_underloaded",
    "print-table-repeat|pieces,colours,setup_minutes_per_colour,speed_pieces_per_hour,tables,"
    "efficiency_bp",
    "6000;6;45;300;2;8000|setup_hours=4.5000;run_hours=12.5000;total_hours=17.0000;"
    "setup_share_pct=26.47;effective_pieces_per_hour=352.94;verdict=print_run_efficient",
    "1000;6;45;300;2;8000|verdict=setup_dominated",
    "inspection-table-throughput|metres,speed_m_per_minute,tables,total_stop_minutes",
    "12000;20;3;180|running_minutes=200.00;elapsed_minutes=260.00;elapsed_hours=4.3333;"
    "effective_metres_per_hour=2769.23;stop_share_pct=23.08;verdict=inspection_stop_heavy",
    "12000;20;3;30|verdict=inspection_flowing",
)

OPERATIONS_REFUSALS = refusal_rows(
    "bundle-flow-time|stage_minutes=30,45,20;stations=2,3;bundles=40|length_mismatch",
    "wash-machine-load-factor|load_kg=250;capacity_kg=200;cycle_minutes=75",
)


@calc_cases(OPERATIONS_CASES, group="production")
def test_operations_model_cases() -> None:
    pass


@calc_refusals(OPERATIONS_REFUSALS)
def test_operations_model_refusals() -> None:
    pass
