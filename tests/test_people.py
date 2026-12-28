"""Line output history, roster health and absence cover outcomes."""

from __future__ import annotations

from tests.conftest import Cli, mark_absent, operator, produce, small_line


def test_line_output_aggregates_days(factory: Cli) -> None:
    produce(factory, 400, entry_date="2026-03-19", hour=9, defects=4)
    produce(factory, 100, entry_date="2026-03-19", hour=10, defects=1)
    produce(factory, 300, entry_date="2026-03-20", hour=9, defects=30)
    line_output_result = factory.ok(
        "sewing-line output", key="L-1", from_date="2026-03-19", to_date="2026-03-20"
    )
    assert line_output_result["verdict"] == "within_limit"
    assert line_output_result["days_worked"] == 2
    assert line_output_result["produced"] == 800
    assert line_output_result["defects"] == 35
    assert line_output_result["defect_rate_pct"] == "4.38"
    assert line_output_result["pieces_per_operator_day"] == "16.00"
    assert line_output_result["best_day"] == "2026-03-19"
    assert line_output_result["worst_day"] == "2026-03-20"
    assert line_output_result["days"][0]["entries"] == 2


def test_line_output_over_limit_and_empty(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-19", hour=9, defects=10)
    line_output_result = factory.refused(
        "sewing-line output",
        key="L-1",
        from_date="2026-03-19",
        to_date="2026-03-19",
        defect_limit_bp=500,
    )
    assert line_output_result["verdict"] == "defects_over_limit"
    assert line_output_result["defect_rate_pct"] == "10.00"
    empty = factory.ok(
        "sewing-line output", key="L-1", from_date="2026-02-01", to_date="2026-02-28"
    )
    assert empty["verdict"] == "no_entries"
    assert empty["best_day"] is None


def test_line_output_range_validated(factory: Cli) -> None:
    reversed_range = factory.refused(
        "sewing-line output", key="L-1", from_date="2026-03-20", to_date="2026-03-19", expect=2
    )
    assert reversed_range["error"] == "date_order"
    wide = factory.refused(
        "sewing-line output", key="L-1", from_date="2025-01-01", to_date="2026-12-31"
    )
    assert wide["error"] == "range_too_wide"


def test_roster_understaffed_with_absence(factory: Cli) -> None:
    small_line(factory, "L-2", 3)
    operator(factory, "L-2", "OP-1", "A", 9000)
    operator(factory, "L-2", "OP-2", "B", 8000)
    operator(factory, "L-2", "OP-3", "B", 7000)
    mark_absent(factory, "OP-3")
    roster_understaffed_result = factory.refused("sewing-line roster", key="L-2")
    assert roster_understaffed_result["verdict"] == "understaffed"
    assert roster_understaffed_result["declared_operators"] == 3
    assert roster_understaffed_result["active_operators"] == 2
    assert roster_understaffed_result["absent_operators"] == 1
    assert roster_understaffed_result["shortfall"] == 1
    assert roster_understaffed_result["absenteeism_pct"] == "33.33"
    assert roster_understaffed_result["avg_active_efficiency_bp"] == 8500
    by_grade = {row["grade"]: row for row in roster_understaffed_result["by_grade"]}
    assert by_grade["A"]["active"] == 1
    assert by_grade["B"] == {"grade": "B", "active": 1, "absent": 1, "left": 0}


def test_roster_staffed_and_high_absence(factory: Cli) -> None:
    small_line(factory, "L-3", 3)
    operator(factory, "L-3", "OP-1", "A", 9000)
    operator(factory, "L-3", "OP-2", "C", 6000)
    operator(factory, "L-3", "OP-3", "D", 5000)
    roster_staffed_result = factory.ok("sewing-line roster", key="L-3")
    assert roster_staffed_result["verdict"] == "staffed"
    assert roster_staffed_result["shortfall"] == 0
    import sqlite3

    with sqlite3.connect(factory.db_path) as conn:
        conn.execute("UPDATE sewing_lines SET operators = 2 WHERE code = 'L-3'")
    mark_absent(factory, "OP-3")
    absent = factory.refused("sewing-line roster", key="L-3")
    assert absent["verdict"] == "high_absence"
    assert absent["absenteeism_pct"] == "33.33"


def test_cover_plan_overtime_math(factory: Cli) -> None:
    cover_plan_result = factory.ok("sewing-line cover-plan", key="L-1", absent=5)
    assert cover_plan_result["verdict"] == "coverable"
    assert cover_plan_result["remaining"] == 20
    assert cover_plan_result["planned_operator_minutes"] == 12000
    assert cover_plan_result["lost_operator_minutes"] == 2400
    assert cover_plan_result["output_loss_pct"] == "20.00"
    assert cover_plan_result["floaters_needed"] == 5
    assert cover_plan_result["overtime_minutes_each"] == 120
    full = factory.ok("sewing-line cover-plan", key="L-1", absent=0)
    assert full["verdict"] == "full_crew"
    assert full["overtime_minutes_each"] == 0


def test_cover_plan_line_down_and_excess(factory: Cli) -> None:
    down = factory.refused("sewing-line cover-plan", key="L-1", absent=25)
    assert down["verdict"] == "line_down"
    assert down["remaining"] == 0
    excess = factory.refused("sewing-line cover-plan", key="L-1", absent=26)
    assert excess["error"] == "absent_exceeds_operators"
