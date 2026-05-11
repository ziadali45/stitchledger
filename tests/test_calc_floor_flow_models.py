"""Exact outcomes for floor-flow calculators.

Hand-derived: a 1:2:1 marker for 240/500/260 needs 260 markers and
overcuts 40 of 1,000; 180 plies at 2.5 mm under a 200 mm knife split
into three lays; a 150 m roll yields 22 lays of a 6.5 m marker.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CUTTING_FLOW_CASES = calc_rows(
    "marker-ratio-mix-plan|s_ratio,m_ratio,l_ratio,s_qty,m_qty,l_qty",
    "1;2;1;240;500;260|markers=260;cut_m=520;overcut_pieces=40;overcut_pct=4.00;"
    "verdict=ratio_balanced",
    "1;1;1;100;100;200|markers=200;overcut_pieces=200;overcut_pct=50.00;"
    "verdict=overcut_heavy",
    "lay-height-limit|plies,ply_thickness_mm,max_height_mm,garments_per_marker",
    "180;2.5;200;12|max_plies_per_lay=80;lays_required=3;last_lay_plies=20;"
    "tallest_lay_height_mm=200.0;pieces=2160;verdict=split_lay",
    "60;2.5;200;12|lays_required=1;last_lay_plies=60;tallest_lay_height_mm=150.0;"
    "verdict=single_lay",
    "end-loss-allowance|marker_length_m,end_loss_cm,plies,garments_per_marker",
    "6.5;5;80;12|net_metres=520.00;end_loss_metres=8.00;gross_metres=528.00;"
    "loss_pct=1.52;metres_per_garment=0.5500;verdict=end_loss_held",
    "4;10;50;8|gross_metres=210.00;loss_pct=4.76;verdict=end_loss_high",
    "roll-lay-yield|roll_length_m,marker_length_m,garments_per_marker,splice_m,min_reusable_m",
    "150;6.5;12;0.1;2|lays_per_roll=22;pieces_per_roll=264;remainder_metres=4.80;"
    "utilisation_pct=95.33;verdict=remainder_reusable",
    "100;9.8;10;0.2;2|lays_per_roll=10;remainder_metres=0.00;utilisation_pct=98.00;"
    "verdict=remainder_scrap",
    "shade-bundle-plan|shade_a_pieces,shade_b_pieces,shade_c_pieces,bundle_size",
    "230;180;90;50|bundles_a=5;bundles_b=4;bundles_c=2;total_bundles=11;"
    "partial_bundles=3;slack_pieces=50;verdict=shade_fragmented",
    "200;150;100;50|total_bundles=9;partial_bundles=0;slack_pieces=0;"
    "verdict=shade_bundled",
    "cutting-table-throughput|tables,lays_per_table,plies,garments_per_marker,"
    "shift_minutes,target_pieces",
    "2;6;80;12;480;12000|pieces_per_shift=11520;minutes_per_lay=80.00;"
    "pieces_per_hour=1440.00;shortfall_pieces=480;verdict=cutting_short",
    "2;6;80;12;480;10000|shortfall_pieces=0;verdict=cutting_meets_target",
    "blade-resharpen-plan|plies_per_lay,lays,blade_life_ply_lays",
    "80;6;200|ply_lays=480;blades_used=3;resharpens=2;remaining_ply_lays=120;"
    "life_used_pct=80.00;verdict=blade_life_left",
    "80;5;200|blades_used=2;remaining_ply_lays=0;verdict=blade_change_due",
    "marker-width-utilisation|fabric_width_cm,marker_width_cm,selvedge_cm",
    "180;162;1.5|usable_width_cm=177.0;utilisation_pct=91.53;waste_width_cm=15.0;"
    "waste_pct=8.47;verdict=width_held",
    "180;150;1.5|utilisation_pct=84.75;waste_width_cm=27.0;verdict=width_waste_high",
)

CUTTING_FLOW_REFUSALS = refusal_rows(
    "marker-ratio-mix-plan|s_ratio=0;m_ratio=2;l_ratio=1;s_qty=10;m_qty=20;l_qty=10",
    "lay-height-limit|plies=10;ply_thickness_mm=250;max_height_mm=200;"
    "garments_per_marker=12",
    "roll-lay-yield|roll_length_m=5;marker_length_m=6;garments_per_marker=12",
    "marker-width-utilisation|fabric_width_cm=180;marker_width_cm=178;selvedge_cm=1.5",
    "shade-bundle-plan|shade_a_pieces=10;shade_b_pieces=10;shade_c_pieces=10;bundle_size=0",
)


@calc_cases(CUTTING_FLOW_CASES, group="production")
def test_cutting_flow_exact_outcomes() -> None:
    """Cutting case table above carries the exact assertions."""


@calc_refusals(CUTTING_FLOW_REFUSALS)
def test_cutting_flow_refusals() -> None:
    """Cutting refusal table above carries the typed refusals."""

SEWING_BALANCE_CASES = calc_rows(
    "operation-split-balance|operation_smv,operators_assigned,pitch_seconds",
    "2.4;3;60|load_seconds_per_piece=48.00;utilisation_pct=80.00;spare_seconds=12.00;"
    "station_pieces_per_hour=75.00;verdict=operation_balanced",
    "3.6;3;60|load_seconds_per_piece=72.00;utilisation_pct=120.00;"
    "verdict=operation_overloaded",
    "helper-ratio-plan|operators,helpers,target_helper_bp",
    "40;8;2500|required_helpers=14;helper_gap=6;current_helper_share_pct=16.67;"
    "verdict=helper_short",
    "40;14;2500|required_helpers=14;helper_gap=0;current_helper_share_pct=25.93;"
    "verdict=helper_covered",
    "absentee-cover-plan|operators,absent,floaters,smv_minutes,shift_minutes,"
    "efficiency_bp,target_pieces",
    "25;3;2;12.5;480;8000;800|present_operators=24;capacity_pieces=737;"
    "uncovered_absences=1;shortfall_pieces=63;verdict=cover_short",
    "25;3;3;12.5;480;8000;700|present_operators=25;capacity_pieces=768;"
    "uncovered_absences=0;shortfall_pieces=0;verdict=cover_holds",
    "learning-curve-output|first_day_pieces,improvement_bp,days,target_day_pieces",
    "400;1000;5;600|day_pieces=585.64;cumulative_pieces=2442.04;growth_pct=46.41;"
    "verdict=ramp_slow",
    "400;1000;6;600|day_pieces=644.20;cumulative_pieces=3086.24;growth_pct=61.05;"
    "verdict=ramp_reached",
    "skill-grade-mix-output|grade_a,grade_b,grade_c,eff_a_bp,eff_b_bp,eff_c_bp,"
    "smv_minutes,shift_minutes,plan_efficiency_bp",
    "10;10;5;9500;8500;7000;12.5;480;8000|operators=25;"
    "weighted_efficiency_pct=86.00;capacity_pieces=825;earned_minutes=10320.00;"
    "verdict=mix_meets_plan",
    "10;10;5;9500;8500;7000;12.5;480;9000|weighted_efficiency_pct=86.00;"
    "verdict=mix_below_plan",
)

SEWING_BALANCE_REFUSALS = refusal_rows(
    "operation-split-balance|operation_smv=2.4;operators_assigned=0;pitch_seconds=60",
    "helper-ratio-plan|operators=40;helpers=8;target_helper_bp=9500",
    "absentee-cover-plan|operators=25;absent=30;floaters=2;smv_minutes=12.5;"
    "shift_minutes=480;efficiency_bp=8000;target_pieces=800",
    "learning-curve-output|first_day_pieces=400;improvement_bp=1000;days=0;"
    "target_day_pieces=600",
)


@calc_cases(SEWING_BALANCE_CASES, group="production")
def test_sewing_balance_exact_outcomes() -> None:
    """Sewing-balance case table above carries the exact assertions."""


@calc_refusals(SEWING_BALANCE_REFUSALS)
def test_sewing_balance_refusals() -> None:
    """Sewing-balance refusal table above carries the typed refusals."""

OPERATOR_WIP_CASES = calc_rows(
    "operator-earning-rate|pieces,smv_minutes,rate_cents_per_earned_minute,shift_minutes",
    "40;12.5;2;480|earned_minutes=500.00;pay_cents=1000;efficiency_pct=104.17;"
    "pay_cents_per_hour=125.00;verdict=earning_above_shift",
    "32;12.5;2;480|earned_minutes=400.00;pay_cents=800;efficiency_pct=83.33;"
    "pay_cents_per_hour=100.00;verdict=earning_within_shift",
    "line-wip-buffer-hours|wip_pieces,hourly_output,min_buffer_hours",
    "600;200;4|buffer_hours=3.00;required_wip_pieces=800;wip_gap_pieces=200;"
    "verdict=buffer_thin",
    "1000;200;4|buffer_hours=5.00;wip_gap_pieces=0;verdict=buffer_held",
    "changeover-sequence-loss|changeovers,minutes_each,operators,smv_minutes,"
    "allowance_pieces",
    "3;20;25;12.5;100|lost_operator_minutes=1500.00;lost_pieces=120;"
    "pieces_per_changeover=40.00;verdict=changeover_heavy",
    "3;20;25;12.5;150|lost_pieces=120;verdict=changeover_held",
    "overtime-line-output|operators,overtime_minutes,smv_minutes,efficiency_bp,"
    "premium_cents_per_hour,target_cents_per_piece",
    "25;120;12.5;8000;150;50|extra_pieces=192;overtime_cost_cents=7500;"
    "cost_per_piece_cents=39.06;verdict=overtime_pays",
    "25;120;12.5;8000;150;30|cost_per_piece_cents=39.06;verdict=overtime_expensive",
)

OPERATOR_WIP_REFUSALS = refusal_rows(
    "operator-earning-rate|pieces=40;smv_minutes=12.5;"
    "rate_cents_per_earned_minute=0;shift_minutes=480",
    "line-wip-buffer-hours|wip_pieces=600;hourly_output=0;min_buffer_hours=4",
    "changeover-sequence-loss|changeovers=0;minutes_each=20;operators=25;"
    "smv_minutes=12.5;allowance_pieces=100",
)


@calc_cases(OPERATOR_WIP_CASES, group="production")
def test_operator_wip_exact_outcomes() -> None:
    """Operator and WIP case table above carries the exact assertions."""


@calc_refusals(OPERATOR_WIP_REFUSALS)
def test_operator_wip_refusals() -> None:
    """Operator and WIP refusal table above carries the typed refusals."""

NEEDLE_THREAD_CASES = calc_rows(
    "bottleneck-relief-transfer|bottleneck_smv,donor_smv,pitch_seconds,transfer_smv",
    "1.4;0.5;60;0.4|bottleneck_load_seconds=60.00;donor_load_seconds=54.00;"
    "headroom_seconds=0.00;verdict=relief_balanced",
    "1.6;0.7;60;0.5|bottleneck_load_seconds=66.00;donor_load_seconds=72.00;"
    "headroom_seconds=-12.00;verdict=relief_unbalanced",
    "needle-change-schedule|machines,pieces_per_machine_shift,needle_life_pieces,"
    "shifts,spare_bp,stock_needles",
    "25;400;1500;5;1000;40|needles_per_machine=2;needles_total=50;"
    "needles_with_spares=55;stock_gap_needles=15;verdict=needle_stock_short",
    "25;400;1500;5;1000;60|stock_gap_needles=0;verdict=needle_stock_held",
    "thread-cone-changeover|thread_m_per_garment,cone_length_m,pieces,waste_bp,"
    "min_pieces_per_cone",
    "180;5000;1000;500;30|gross_thread_metres=189000.00;cones_required=38;"
    "pieces_per_cone=26;leftover_thread_metres=1000.00;verdict=cone_change_frequent",
    "90;5000;1000;500;30|cones_required=19;pieces_per_cone=52;verdict=cone_run_long",
    "bobbin-refill-rhythm|bobbin_thread_m,thread_m_per_piece,pieces_per_hour,"
    "shift_minutes,min_minutes_between_refills",
    "80;2.5;60;480;30|pieces_per_bobbin=32;minutes_between_refills=32.00;"
    "refills_per_shift=15;verdict=refill_held",
    "80;5;60;480;30|pieces_per_bobbin=16;minutes_between_refills=16.00;"
    "refills_per_shift=30;verdict=refill_frequent",
)

NEEDLE_THREAD_REFUSALS = refusal_rows(
    "bottleneck-relief-transfer|bottleneck_smv=1.4;donor_smv=0.5;pitch_seconds=60;"
    "transfer_smv=1.4",
    "needle-change-schedule|machines=25;pieces_per_machine_shift=400;"
    "needle_life_pieces=0;shifts=5;spare_bp=1000;stock_needles=40",
    "bobbin-refill-rhythm|bobbin_thread_m=2;thread_m_per_piece=2.5;"
    "pieces_per_hour=60;shift_minutes=480;min_minutes_between_refills=30",
)


@calc_cases(NEEDLE_THREAD_CASES, group="production")
def test_needle_thread_exact_outcomes() -> None:
    """Needle and thread case table above carries the exact assertions."""


@calc_refusals(NEEDLE_THREAD_REFUSALS)
def test_needle_thread_refusals() -> None:
    """Needle and thread refusal table above carries the typed refusals."""

BUNDLE_WIP_CASES = calc_rows(
    "bundle-queue-wait|bundles_ahead,bundle_size,hourly_output,max_wait_hours",
    "12;50;200;2|pieces_ahead=600;wait_hours=3.00;excess_wait_hours=1.00;"
    "verdict=queue_long",
    "6;50;200;2|pieces_ahead=300;wait_hours=1.50;excess_wait_hours=0.00;"
    "verdict=queue_held",
    "bundle-launch-interval|hourly_target,bundle_size,shift_minutes,min_interval_minutes",
    "240;40;480;10|minutes_between_launches=10.00;bundles_per_shift=48;"
    "pieces_per_shift=1920;verdict=launch_steady",
    "480;40;480;10|minutes_between_launches=5.00;bundles_per_shift=96;"
    "verdict=launch_frequent",
    "wip-ageing-value|wip_pieces,unit_cost_cents,days_aged,carrying_bp_per_day,max_days",
    "2000;625;14;10;7|wip_value_cents=1250000;carrying_cost_cents=17500;"
    "value_per_day_cents=1250;verdict=wip_stale",
    "2000;625;5;10;7|carrying_cost_cents=6250;verdict=wip_fresh",
    "wip-stage-imbalance|cut_pieces,sewing_pieces,finishing_pieces,max_ratio",
    "3000;1000;500;3|total_wip_pieces=4500;stage_ratio=6.0000;"
    "sewing_share_pct=22.22;finishing_share_pct=11.11;verdict=stage_imbalanced",
    "1200;1000;800;3|total_wip_pieces=3000;stage_ratio=1.5000;"
    "sewing_share_pct=33.33;verdict=stage_balanced",
)

BUNDLE_WIP_REFUSALS = refusal_rows(
    "bundle-queue-wait|bundles_ahead=12;bundle_size=0;hourly_output=200;max_wait_hours=2",
    "wip-ageing-value|wip_pieces=2000;unit_cost_cents=0;days_aged=14;"
    "carrying_bp_per_day=10;max_days=7",
    "wip-stage-imbalance|cut_pieces=3000;sewing_pieces=0;finishing_pieces=500;"
    "max_ratio=3",
)


@calc_cases(BUNDLE_WIP_CASES, group="production")
def test_bundle_wip_exact_outcomes() -> None:
    """Bundle and WIP case table above carries the exact assertions."""


@calc_refusals(BUNDLE_WIP_REFUSALS)
def test_bundle_wip_refusals() -> None:
    """Bundle and WIP refusal table above carries the typed refusals."""

FINISHING_FLOW_CASES = calc_rows(
    "pressing-station-load|pieces,press_minutes,stations,shift_minutes",
    "1200;1.5;4;480|press_minutes_needed=1800.00;station_minutes_available=1920.00;"
    "utilisation_pct=93.75;stations_needed=4;verdict=pressing_held",
    "1600;1.5;4;480|utilisation_pct=125.00;stations_needed=5;"
    "verdict=pressing_overloaded",
    "folding-bagging-rate|folders,pieces_per_hour_each,hours,defect_bp,target_good",
    "6;90;8;200;4200|gross_pieces=4320;good_pieces=4233;defective_pieces=87;"
    "verdict=folding_meets",
    "6;90;8;200;4300|good_pieces=4233;verdict=folding_short",
    "steam-press-consumption|pieces,steam_kg_per_piece,boiler_kg_per_hour,hours",
    "2000;0.35;100;8|steam_kg=700.00;boiler_capacity_kg=800.00;"
    "utilisation_pct=87.50;verdict=boiler_held",
    "3000;0.35;100;8|steam_kg=1050.00;utilisation_pct=131.25;"
    "verdict=boiler_overloaded",
    "finishing-rework-capacity|pieces,rework_bp,rework_minutes,operators,shift_minutes",
    "4000;300;6;3;480|rework_pieces=120;rework_minutes_needed=720.00;"
    "operator_minutes_available=1440.00;utilisation_pct=50.00;verdict=rework_held",
    "4000;800;6;3;480|rework_pieces=320;utilisation_pct=133.33;"
    "verdict=rework_overloaded",
)

FINISHING_FLOW_REFUSALS = refusal_rows(
    "pressing-station-load|pieces=1200;press_minutes=1.5;stations=0;shift_minutes=480",
    "steam-press-consumption|pieces=2000;steam_kg_per_piece=0;"
    "boiler_kg_per_hour=100;hours=8",
    "finishing-rework-capacity|pieces=4000;rework_bp=300;rework_minutes=6;"
    "operators=0;shift_minutes=480",
)


@calc_cases(FINISHING_FLOW_CASES, group="production")
def test_finishing_flow_exact_outcomes() -> None:
    """Finishing case table above carries the exact assertions."""


@calc_refusals(FINISHING_FLOW_REFUSALS)
def test_finishing_flow_refusals() -> None:
    """Finishing refusal table above carries the typed refusals."""

PACKING_FLOW_CASES = calc_rows(
    "tag-label-application|pieces,labels_per_piece,labels_per_roll,waste_bp,stock_rolls",
    "4000;2;1000;250;9|labels_required=8200;rolls_required=9;leftover_labels=800;"
    "roll_gap=0;verdict=label_stock_held",
    "4000;2;1000;250;8|rolls_required=9;roll_gap=1;verdict=label_stock_short",
    "carton-ratio-assortment|carton_capacity,s_ratio,m_ratio,l_ratio,order_pieces",
    "48;1;2;1;1000|s_per_carton=12;m_per_carton=24;l_per_carton=12;"
    "cartons_required=21;packed_pieces=1008;overpack_pieces=8;"
    "verdict=assortment_overpack",
    "48;1;2;1;960|cartons_required=20;overpack_pieces=0;verdict=assortment_exact",
    "carton-cube-fill|garment_volume_litres,carton_volume_litres,max_fill_bp,min_fill_bp",
    "1.2;60;9000;8500|pieces_per_carton=45;usable_volume_litres=54.00;"
    "fill_pct=90.00;verdict=carton_filled",
    "1.2;60;9000;9500|pieces_per_carton=45;fill_pct=90.00;"
    "verdict=carton_underfilled",
    "packing-station-balance|packers,minutes_per_carton,cartons,shift_minutes",
    "4;6;300;480|packing_minutes_needed=1800.00;packer_minutes_available=1920.00;"
    "utilisation_pct=93.75;cartons_per_hour=40.00;verdict=packing_held",
    "4;6;360;480|utilisation_pct=112.50;verdict=packing_overloaded",
)

PACKING_FLOW_REFUSALS = refusal_rows(
    "carton-ratio-assortment|carton_capacity=50;s_ratio=1;m_ratio=2;l_ratio=1;"
    "order_pieces=1000",
    "carton-cube-fill|garment_volume_litres=70;carton_volume_litres=60;"
    "max_fill_bp=9000;min_fill_bp=8500",
    "packing-station-balance|packers=0;minutes_per_carton=6;cartons=300;"
    "shift_minutes=480",
)


@calc_cases(PACKING_FLOW_CASES, group="production")
def test_packing_flow_exact_outcomes() -> None:
    """Packing case table above carries the exact assertions."""


@calc_refusals(PACKING_FLOW_REFUSALS)
def test_packing_flow_refusals() -> None:
    """Packing refusal table above carries the typed refusals."""

PACKING_CUTTING_CASES = calc_rows(
    "polybag-carton-reconciliation|pieces,polybags,pieces_per_carton,cartons_packed",
    "1000;950;48;20|expected_cartons=21;polybag_shortage=50;carton_gap=1;"
    "verdict=packing_material_short",
    "1000;1000;48;21|expected_cartons=21;polybag_shortage=0;carton_gap=0;"
    "verdict=packing_material_held",
    "carton-weight-limit-split|pieces,garment_weight_g,carton_tare_kg,max_gross_kg",
    "1000;250;0.8;20|pieces_per_carton=76;cartons_required=14;"
    "average_gross_kg=18.66;verdict=weight_limited_split",
    "50;250;0.8;20|pieces_per_carton=76;cartons_required=1;"
    "average_gross_kg=13.30;verdict=fits_one_carton",
    "spreader-advance-rate|marker_length_m,spreader_speed_m_per_min,plies,lays,"
    "shift_minutes",
    "6.5;30;80;4;480|metres_spread_per_lay=520.00;minutes_per_lay=17.33;"
    "total_spreading_minutes=69.33;lays_per_shift=27;verdict=spreading_held",
    "6.5;30;80;30;480|total_spreading_minutes=520.00;verdict=spreading_bottleneck",
    "auto-cutter-queue|lays_waiting,cut_minutes_per_lay,cutters,shift_minutes",
    "30;25;2;480|clearance_minutes=375.00;utilisation_pct=78.13;"
    "lays_per_shift=38;verdict=cutter_queue_held",
    "50;25;2;480|clearance_minutes=625.00;utilisation_pct=130.21;"
    "verdict=cutter_queue_long",
)

PACKING_CUTTING_REFUSALS = refusal_rows(
    "polybag-carton-reconciliation|pieces=1000;polybags=950;pieces_per_carton=0;"
    "cartons_packed=20",
    "carton-weight-limit-split|pieces=1000;garment_weight_g=30000;"
    "carton_tare_kg=0.8;max_gross_kg=20",
    "auto-cutter-queue|lays_waiting=30;cut_minutes_per_lay=25;cutters=0;"
    "shift_minutes=480",
)


@calc_cases(PACKING_CUTTING_CASES, group="production")
def test_packing_cutting_exact_outcomes() -> None:
    """Packing and cutting case table above carries the exact assertions."""


@calc_refusals(PACKING_CUTTING_REFUSALS)
def test_packing_cutting_refusals() -> None:
    """Packing and cutting refusal table above carries the typed refusals."""

THREAD_LEAD_CASES = calc_rows(
    "seam-thread-length|seam_length_cm,stitches_per_cm,thread_per_stitch_mm,"
    "seams_per_garment,max_thread_m",
    "80;4;12;6;20|stitches_per_garment=1920;thread_metres_per_garment=23.0400;"
    "verdict=thread_heavy",
    "80;4;12;6;30|thread_metres_per_garment=23.0400;verdict=thread_held",
    "cut-piece-inspection-sample|bundles,pieces_per_bundle,sample_bp,"
    "minutes_per_piece,inspectors,shift_minutes",
    "40;50;500;0.5;2;480|total_pieces=2000;sample_pieces=100;"
    "inspection_minutes_needed=50.00;utilisation_pct=5.21;verdict=inspection_held",
    "40;50;5000;2;2;480|sample_pieces=1000;inspection_minutes_needed=2000.00;"
    "utilisation_pct=208.33;verdict=inspection_overloaded",
    "throughput-lead-time|wip_pieces,daily_output,target_lead_days",
    "6000;1500;3|lead_days=4.00;wip_cap_pieces=4500;excess_wip_pieces=1500;"
    "verdict=lead_time_long",
    "3000;1500;3|lead_days=2.00;excess_wip_pieces=0;verdict=lead_time_held",
)

THREAD_LEAD_REFUSALS = refusal_rows(
    "seam-thread-length|seam_length_cm=80;stitches_per_cm=0;"
    "thread_per_stitch_mm=12;seams_per_garment=6;max_thread_m=20",
    "throughput-lead-time|wip_pieces=6000;daily_output=0;target_lead_days=3",
)


@calc_cases(THREAD_LEAD_CASES, group="production")
def test_thread_lead_exact_outcomes() -> None:
    """Thread and lead-time case table above carries the exact assertions."""


@calc_refusals(THREAD_LEAD_REFUSALS)
def test_thread_lead_refusals() -> None:
    """Thread and lead-time refusal table above carries the typed refusals."""
