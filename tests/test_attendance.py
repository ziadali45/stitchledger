"""Attendance and skill outcomes: absence cost, single cover, training."""

from __future__ import annotations

from tests.conftest import Cli


def operator(cli: Cli, code: str, grade: str, efficiency: int) -> None:
    cli.create(
        "line-operator",
        operator_code=code,
        name=f"Operator {code}",
        skill_grade=grade,
        efficiency_bp=efficiency,
    )


def entry(cli: Cli, hour: int, produced: int, present: int) -> None:
    cli.create(
        "production-entry",
        entry_date="2026-03-20",
        hour=hour,
        produced=produced,
        defects=0,
        operators_present=present,
    )


def test_attendance_impact_prices_absence(factory: Cli) -> None:
    entry(factory, 9, 800, 20)
    entry(factory, 10, 800, 20)
    attendance_impact_result = factory.negative(
        "sewing-line", "attendance", "--key", "L-1", "--period", "2026-03"
    )
    assert attendance_impact_result["roster_operators"] == 25
    assert attendance_impact_result["missing_operator_hours"] == 10
    assert attendance_impact_result["absenteeism_pct"] == "20.00"
    assert attendance_impact_result["pieces_per_operator_hour"] == "40.00"
    assert attendance_impact_result["estimated_lost_pieces"] == 400
    assert attendance_impact_result["verdict"] == "high_absence"


def test_attendance_full_crew_normal(factory: Cli) -> None:
    entry(factory, 9, 1000, 25)
    attendance_full_result = factory.ok("sewing-line attendance", key="L-1", period="2026-03")
    assert attendance_full_result["absenteeism_pct"] == "0.00"
    assert attendance_full_result["estimated_lost_pieces"] == 0
    assert attendance_full_result["verdict"] == "normal"
    empty = factory.ok("sewing-line attendance", key="L-1", period="2026-02")
    assert empty["entry_hours"] == 0
    assert empty["verdict"] == "normal"


def test_skill_matrix_single_cover(factory: Cli) -> None:
    operator(factory, "OP-1", "A", 9000)
    operator(factory, "OP-2", "B", 7000)
    matrix = factory.negative("people", "skill-matrix")
    assert matrix["verdict"] == "single_cover_risk"
    assert len(matrix["single_cover"]) == 2
    operator(factory, "OP-3", "A", 8500)
    operator(factory, "OP-4", "B", 7500)
    matrix = factory.ok("people skill-matrix")
    assert matrix["verdict"] == "covered"
    grade_a = next(row for row in matrix["rows"] if row["skill_grade"] == "A")
    assert grade_a["operators"] == 2
    assert grade_a["avg_efficiency_bp"] == 8750


def test_training_plan_sessions(factory: Cli) -> None:
    operator(factory, "OP-1", "A", 9000)
    operator(factory, "OP-2", "B", 7000)
    operator(factory, "OP-3", "C", 8200)
    plan = factory.negative("people", "training-plan", "--target-efficiency-bp", "8500")
    assert plan["operators_below_target"] == 2
    first, second = plan["rows"]
    assert first["operator_code"] == "OP-2"
    assert first["gap_bp"] == 1500
    assert first["sessions_needed"] == 3
    assert second["sessions_needed"] == 1
    assert plan["total_sessions"] == 4
    plan = factory.ok("people training-plan", target_efficiency_bp=7000)
    assert plan["verdict"] == "at_target"
    assert plan["rows"] == []
