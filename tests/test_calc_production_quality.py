"""Exact calculator outcomes for production and quality arithmetic.

Expected values are hand-computed from the declared formulas; the table
asserts the named outputs exactly, including Decimal scale.
"""

from __future__ import annotations

import pytest

from stitchledger.engine import list_calcs, registry, run_calc
from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows, refused_call

PRODUCTION_QUALITY_CASES = calc_rows(
    "smv|observed_minutes,rating_pct,allowance_pct",
    "10;110;15|basic_minutes=11.0000;smv_minutes=12.6500",
    "line-capacity|operators,shift_minutes,smv_minutes,efficiency_bp",
    "25;480;12.5;6000|capacity_pieces=576;earned_minutes=7200.00",
    "efficiency|produced,smv_minutes,attended_minutes",
    "500;12.5;12000|earned_minutes=6250.00;efficiency_pct=52.08",
    "operators-required|target_pieces,smv_minutes,shift_minutes,efficiency_bp",
    "576;12.5;480;6000|operators_exact=25.0000;operators_required=25",
    "pitch-time|smv_minutes,operators",
    "12.5;25|pitch_seconds=30.00;pieces_per_hour=120.00",
    "bottleneck|operation_smv,pitch_seconds",
    "1.2;30|operators_exact=2.4000;operators_assigned=3;utilisation_pct=80.00",
    "dhu|inspected,defects,defective_pieces",
    "500;10;8|dhu=2.00;defective_pct=1.60;right_first_time_pct=98.40",
    "fabric-required|quantity,consumption_m,wastage_bp,roll_length_m",
    "1000;1.2;300;150|net_metres=1200.00;gross_metres=1236.00;rolls_required=9;"
    "leftover_metres=114.00",
    "marker-efficiency|pattern_area_m2,marker_area_m2",
    "8.2;10|efficiency_pct=82.00;waste_pct=18.00",
    "lay-quantity|garments_per_marker,plies,marker_length_m,defect_bp",
    "6;80;6.5;100|gross_pieces=480;good_pieces=475;fabric_metres=520.00",
    "four-point|points,length_yards,width_inches",
    "30;1640;71|points_per_100_sq_yd=0.93;verdict=accept",
    "shrinkage|before_length_cm,after_length_cm,before_width_cm,after_width_cm",
    "100;97;180;178.2|length_change_pct=-3.00;width_change_pct=-1.00",
    "gsm-check|swatch_grams,swatch_area_cm2,spec_gsm",
    "1.8;100;180|gsm=180.00;low_gsm=171.00;high_gsm=189.00;verdict=within",
    "wip-days|wip_pieces,daily_output",
    "2500;500|wip_days=5.00;wip_pieces=2500",
    "overtime-cost|overtime_hours,hourly_rate_cents,multiplier,operators",
    "2;300;1.5;25|overtime_cost_cents=22500;premium_cents=7500;overtime_cost_usd=225.00",
    "cut-to-ship|cut_pieces,shipped_pieces",
    "1000;995|short_pieces=5;short_pct=0.50;verdict=within_allowance",
    "remnant-usable|remnant_m,consumption_m",
    "10;1.2|garments=8;leftover_m=0.40;leftover_usable=False",
    "thread-consumption|seam_length_m,thread_ratio,quantity,cone_metres",
    "8;2.5;1000;5000|thread_per_garment_m=20.00;total_thread_m=20000.00;cones_required=4",
    "aql-plan|lot_size,aql",
    "1000;2.5|code_letter=J;sample_size=80;accept_no=7;reject_no=8",
    "aql-verdict|lot_size,aql,defects_found",
    "1000;2.5;8|verdict=reject;accept_no=7",
    "acceptance-probability|sample_size,accept_no,defect_rate_pct",
    "80;7;2.5|lambda=2.0000;acceptance_probability=0.9989",
    "pareto-share|top_defects,total_defects",
    "30;50|top_share_pct=60.00;remaining=20",
    "defect-rate-ci|inspected,defective",
    "500;10|rate_pct=2.00;low_pct=1.09;high_pct=3.64",
    "process-capability|mean,std_dev,lower_spec,upper_spec",
    "50;1;47;53|cp=1.0000;cpk=1.0000;verdict=marginal",
    "gauge-rr|gauge_std_dev,total_std_dev,tolerance",
    "0.3;1;6|pct_study_variation=30.00;pct_tolerance=30.00;verdict=marginal",
    "rolled-yield|stage1_bp,stage2_bp,stage3_bp",
    "9800;9700;9900|rolled_yield_pct=94.11;defects_per_million=58906",
    "sigma-level|defects,opportunities",
    "34;100000|dpmo=340;sigma_level=4.90",
    "rework-cost|quantity,minutes_each,labour_rate_cents_per_minute,material_cents_each",
    "100;6;8;5|rework_cost_cents=5300;cost_per_piece_cents=53",
    "audit-score|points_earned,points_possible",
    "85;100|score_pct=85.00;grade=acceptable;critical_findings=0",
    "sample-size|expected_rate_pct,margin_pct",
    "5;2|sample_size=457;exact=456.19",
    "inspection-cost|sample_size,minutes_each,inspector_rate_cents_per_minute,lots",
    "80;0.5;10;4|inspection_minutes=160.00;inspection_cost_cents=1600",
    "escape-rate|packed_pieces,escaped_defects",
    "10000;5|escape_ppm=500;escape_pct=0.05",
)


@calc_cases(PRODUCTION_QUALITY_CASES)
def test_calculator_exact_outcomes() -> None:
    pass


def test_registry_covers_production_and_quality_groups() -> None:
    groups = {calc.group for calc in registry().values()}
    assert groups == {"production", "quality", "finance", "planning"}
    production = list_calcs("production")
    assert all(row["summary"] for row in production["rows"])
    quality = list_calcs("quality")
    assert all(row["summary"] for row in quality["rows"])
    assert list_calcs("nope")["total"] == 0


@pytest.mark.parametrize(
    ("lot", "letter", "sample"),
    [
        (8, "A", 2),
        (9, "B", 3),
        (90, "E", 13),
        (91, "F", 20),
        (1200, "J", 80),
        (1201, "K", 125),
        (500000, "P", 800),
        (500001, "Q", 1250),
    ],
)
def test_aql_lot_boundaries(lot: int, letter: str, sample: int) -> None:
    plan = run_calc("aql-plan", {"lot_size": str(lot), "aql": "2.5"})
    assert plan["code_letter"] == letter
    assert plan["sample_size"] == sample
    assert plan["reject_no"] == int(plan["accept_no"]) + 1


def test_aql_tighter_level_accepts_fewer() -> None:
    accepts = [
        run_calc("aql-plan", {"lot_size": "1000", "aql": aql})["accept_no"]
        for aql in ("1.0", "1.5", "2.5", "4.0")
    ]
    assert accepts == sorted(accepts)
    assert accepts[0] < accepts[-1]


PRODUCTION_QUALITY_REFUSALS = refusal_rows(
    "smv|observed_minutes=10|blank_field",
    "smv|observed_minutes=10;rating_pct=100;bogus=1|unknown_param",
    "efficiency|produced=1;smv_minutes=1;attended_minutes=0",
    "aql-plan|lot_size=100;aql=0.65|bad_choice",
    "dhu|inspected=-5;defects=0;defective_pieces=0",
)


@calc_refusals(PRODUCTION_QUALITY_REFUSALS)
def test_calculator_refusals_are_typed() -> None:
    pass


def test_unknown_calculator_is_typed_refusal() -> None:
    caught = refused_call(run_calc, "no-such-calc", {})
    assert caught.code == "unknown_calc"
    assert caught.exit_code == 2


def test_defaults_apply_only_when_omitted() -> None:
    default = run_calc("smv", {"observed_minutes": "10", "rating_pct": "100"})
    assert str(default["smv_minutes"]) == "11.5000"
    explicit = run_calc(
        "smv", {"observed_minutes": "10", "rating_pct": "100", "allowance_pct": "0"}
    )
    assert str(explicit["smv_minutes"]) == "10.0000"
