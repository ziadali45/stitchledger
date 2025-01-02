"""Exact calculator outcomes for production and quality arithmetic.

Expected values are hand-computed from the declared formulas; the table
asserts the named outputs exactly, including Decimal scale.
"""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import list_calcs, registry, run_calc
from stitchledger.errors import StitchError

CASES: list[tuple[str, dict[str, str], dict[str, object]]] = [
    (
        "smv",
        {"observed_minutes": "10", "rating_pct": "110", "allowance_pct": "15"},
        {"basic_minutes": "11.0000", "smv_minutes": "12.6500"},
    ),
    (
        "line-capacity",
        {"operators": "25", "shift_minutes": "480", "smv_minutes": "12.5", "efficiency_bp": "6000"},
        {"capacity_pieces": 576, "earned_minutes": "7200.00"},
    ),
    (
        "efficiency",
        {"produced": "500", "smv_minutes": "12.5", "attended_minutes": "12000"},
        {"earned_minutes": "6250.00", "efficiency_pct": "52.08"},
    ),
    (
        "operators-required",
        {
            "target_pieces": "576",
            "smv_minutes": "12.5",
            "shift_minutes": "480",
            "efficiency_bp": "6000",
        },
        {"operators_exact": "25.0000", "operators_required": 25},
    ),
    (
        "pitch-time",
        {"smv_minutes": "12.5", "operators": "25"},
        {"pitch_seconds": "30.00", "pieces_per_hour": "120.00"},
    ),
    (
        "bottleneck",
        {"operation_smv": "1.2", "pitch_seconds": "30"},
        {"operators_exact": "2.4000", "operators_assigned": 3, "utilisation_pct": "80.00"},
    ),
    (
        "dhu",
        {"inspected": "500", "defects": "10", "defective_pieces": "8"},
        {"dhu": "2.00", "defective_pct": "1.60", "right_first_time_pct": "98.40"},
    ),
    (
        "fabric-required",
        {"quantity": "1000", "consumption_m": "1.2", "wastage_bp": "300", "roll_length_m": "150"},
        {
            "net_metres": "1200.00",
            "gross_metres": "1236.00",
            "rolls_required": 9,
            "leftover_metres": "114.00",
        },
    ),
    (
        "marker-efficiency",
        {"pattern_area_m2": "8.2", "marker_area_m2": "10"},
        {"efficiency_pct": "82.00", "waste_pct": "18.00"},
    ),
    (
        "lay-quantity",
        {"garments_per_marker": "6", "plies": "80", "marker_length_m": "6.5", "defect_bp": "100"},
        {"gross_pieces": 480, "good_pieces": 475, "fabric_metres": "520.00"},
    ),
    (
        "four-point",
        {"points": "30", "length_yards": "1640", "width_inches": "71"},
        {"points_per_100_sq_yd": "0.93", "verdict": "accept"},
    ),
    (
        "shrinkage",
        {
            "before_length_cm": "100",
            "after_length_cm": "97",
            "before_width_cm": "180",
            "after_width_cm": "178.2",
        },
        {"length_change_pct": "-3.00", "width_change_pct": "-1.00"},
    ),
    (
        "gsm-check",
        {"swatch_grams": "1.8", "swatch_area_cm2": "100", "spec_gsm": "180"},
        {"gsm": "180.00", "low_gsm": "171.00", "high_gsm": "189.00", "verdict": "within"},
    ),
    (
        "wip-days",
        {"wip_pieces": "2500", "daily_output": "500"},
        {"wip_days": "5.00", "wip_pieces": 2500},
    ),
    (
        "overtime-cost",
        {"overtime_hours": "2", "hourly_rate_cents": "300", "multiplier": "1.5", "operators": "25"},
        {"overtime_cost_cents": 22500, "premium_cents": 7500, "overtime_cost_usd": "225.00"},
    ),
    (
        "cut-to-ship",
        {"cut_pieces": "1000", "shipped_pieces": "995"},
        {"short_pieces": 5, "short_pct": "0.50", "verdict": "within_allowance"},
    ),
    (
        "remnant-usable",
        {"remnant_m": "10", "consumption_m": "1.2"},
        {"garments": 8, "leftover_m": "0.40", "leftover_usable": False},
    ),
    (
        "thread-consumption",
        {"seam_length_m": "8", "thread_ratio": "2.5", "quantity": "1000", "cone_metres": "5000"},
        {"thread_per_garment_m": "20.00", "total_thread_m": "20000.00", "cones_required": 4},
    ),
    (
        "aql-plan",
        {"lot_size": "1000", "aql": "2.5"},
        {"code_letter": "J", "sample_size": 80, "accept_no": 7, "reject_no": 8},
    ),
    (
        "aql-verdict",
        {"lot_size": "1000", "aql": "2.5", "defects_found": "8"},
        {"verdict": "reject", "accept_no": 7},
    ),
    (
        "acceptance-probability",
        {"sample_size": "80", "accept_no": "7", "defect_rate_pct": "2.5"},
        {"lambda": "2.0000", "acceptance_probability": "0.9989"},
    ),
    (
        "pareto-share",
        {"top_defects": "30", "total_defects": "50"},
        {"top_share_pct": "60.00", "remaining": 20},
    ),
    (
        "defect-rate-ci",
        {"inspected": "500", "defective": "10"},
        {"rate_pct": "2.00", "low_pct": "1.09", "high_pct": "3.64"},
    ),
    (
        "process-capability",
        {"mean": "50", "std_dev": "1", "lower_spec": "47", "upper_spec": "53"},
        {"cp": "1.0000", "cpk": "1.0000", "verdict": "marginal"},
    ),
    (
        "gauge-rr",
        {"gauge_std_dev": "0.3", "total_std_dev": "1", "tolerance": "6"},
        {"pct_study_variation": "30.00", "pct_tolerance": "30.00", "verdict": "marginal"},
    ),
    (
        "rolled-yield",
        {"stage1_bp": "9800", "stage2_bp": "9700", "stage3_bp": "9900"},
        {"rolled_yield_pct": "94.11", "defects_per_million": 58906},
    ),
    (
        "sigma-level",
        {"defects": "34", "opportunities": "100000"},
        {"dpmo": 340, "sigma_level": "4.90"},
    ),
    (
        "rework-cost",
        {
            "quantity": "100",
            "minutes_each": "6",
            "labour_rate_cents_per_minute": "8",
            "material_cents_each": "5",
        },
        {"rework_cost_cents": 5300, "cost_per_piece_cents": 53},
    ),
    (
        "audit-score",
        {"points_earned": "85", "points_possible": "100"},
        {"score_pct": "85.00", "grade": "acceptable", "critical_findings": 0},
    ),
    (
        "sample-size",
        {"expected_rate_pct": "5", "margin_pct": "2"},
        {"sample_size": 457, "exact": "456.19"},
    ),
    (
        "inspection-cost",
        {
            "sample_size": "80",
            "minutes_each": "0.5",
            "inspector_rate_cents_per_minute": "10",
            "lots": "4",
        },
        {"inspection_minutes": "160.00", "inspection_cost_cents": 1600},
    ),
    (
        "escape-rate",
        {"packed_pieces": "10000", "escaped_defects": "5"},
        {"escape_ppm": 500, "escape_pct": "0.05"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES, ids=[c[0] for c in CASES])
def test_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    calculator_exact_result = run_calc(name, params)
    assert calculator_exact_result["calc"] == name
    for key, calculator_exact_value in expected.items():
        actual = calculator_exact_result[key]
        assert (
            str(actual) if not isinstance(calculator_exact_value, (int, bool)) else actual
        ) == calculator_exact_value, key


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


def test_calculator_refusals_are_typed() -> None:
    with pytest.raises(StitchError) as caught:
        run_calc("no-such-calc", {})
    assert caught.value.code == "unknown_calc"
    assert caught.value.exit_code == 2
    with pytest.raises(StitchError) as caught:
        run_calc("smv", {"observed_minutes": "10"})
    assert caught.value.code == "blank_field"
    with pytest.raises(StitchError) as caught:
        run_calc("smv", {"observed_minutes": "10", "rating_pct": "100", "bogus": "1"})
    assert caught.value.code == "unknown_param"
    with pytest.raises(StitchError) as caught:
        run_calc("efficiency", {"produced": "1", "smv_minutes": "1", "attended_minutes": "0"})
    assert caught.value.code in {"division_by_zero", "out_of_range"}
    with pytest.raises(StitchError) as caught:
        run_calc("aql-plan", {"lot_size": "100", "aql": "0.65"})
    assert caught.value.code == "bad_choice"
    error = refused_call(
        run_calc, "dhu", {"inspected": "-5", "defects": "0", "defective_pieces": "0"}
    )
    assert error.exit_code == 2


def test_defaults_apply_only_when_omitted() -> None:
    default = run_calc("smv", {"observed_minutes": "10", "rating_pct": "100"})
    assert str(default["smv_minutes"]) == "11.5000"
    explicit = run_calc(
        "smv", {"observed_minutes": "10", "rating_pct": "100", "allowance_pct": "0"}
    )
    assert str(explicit["smv_minutes"]) == "10.0000"
