"""Line output history, roster health and absence cover outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def entry(factory: Cli, day: str, hour: int, produced: int, defects: int) -> None:
    factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date=day,
        hour=hour,
        produced=produced,
        defects=defects,
        operators_present=25,
    )


def operator(factory: Cli, line: str, code: str, grade: str, efficiency: int) -> None:
    factory.ok(
        "line-operator create",
        line_id=line,
        operator_code=code,
        name=f"Operator {code}",
        skill_grade=grade,
        efficiency_bp=efficiency,
    )


def small_line(factory: Cli, code: str, operators: int) -> None:
    factory.ok(
        "sewing-line create", code=code, name=f"Line {code}", operators=operators, shift_minutes=480
    )


def test_line_output_aggregates_days(factory: Cli) -> None:
    entry(factory, "2026-03-19", 9, 400, 4)
    entry(factory, "2026-03-19", 10, 100, 1)
    entry(factory, "2026-03-20", 9, 300, 30)
    result = factory.ok(
        "sewing-line output", key="L-1", from_date="2026-03-19", to_date="2026-03-20"
    )
    assert result["verdict"] == "within_limit"
    assert result["days_worked"] == 2
    assert result["produced"] == 800
    assert result["defects"] == 35
    assert result["defect_rate_pct"] == "4.38"
    assert result["pieces_per_operator_day"] == "16.00"
    assert result["best_day"] == "2026-03-19"
    assert result["worst_day"] == "2026-03-20"
    assert result["days"][0]["entries"] == 2


def test_line_output_over_limit_and_empty(factory: Cli) -> None:
    entry(factory, "2026-03-19", 9, 100, 10)
    result = factory.refused(
        "sewing-line output",
        key="L-1",
        from_date="2026-03-19",
        to_date="2026-03-19",
        defect_limit_bp=500,
    )
    assert result["verdict"] == "defects_over_limit"
    assert result["defect_rate_pct"] == "10.00"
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
    # line-operator has no code; address by numeric id via list order.
    roster = factory.ok("line-operator list", limit=50)
    third = [row for row in roster["rows"] if row["operator_code"] == "OP-3"][0]
    factory.ok("line-operator transition", key=str(third["id"]), to="absent")
    result = factory.refused("sewing-line roster", key="L-2")
    assert result["verdict"] == "understaffed"
    assert result["declared_operators"] == 3
    assert result["active_operators"] == 2
    assert result["absent_operators"] == 1
    assert result["shortfall"] == 1
    assert result["absenteeism_pct"] == "33.33"
    assert result["avg_active_efficiency_bp"] == 8500
    by_grade = {row["grade"]: row for row in result["by_grade"]}
    assert by_grade["A"]["active"] == 1
    assert by_grade["B"] == {"grade": "B", "active": 1, "absent": 1, "left": 0}


def test_roster_staffed_and_high_absence(factory: Cli) -> None:
    small_line(factory, "L-3", 2)
    operator(factory, "L-3", "OP-1", "A", 9000)
    operator(factory, "L-3", "OP-2", "C", 6000)
    result = factory.ok("sewing-line roster", key="L-3")
    assert result["verdict"] == "staffed"
    assert result["shortfall"] == 0
    operator(factory, "L-3", "OP-3", "D", 5000)
    roster = factory.ok("line-operator list", limit=50)
    third = [row for row in roster["rows"] if row["operator_code"] == "OP-3"][0]
    factory.ok("line-operator transition", key=str(third["id"]), to="absent")
    absent = factory.refused("sewing-line roster", key="L-3")
    assert absent["verdict"] == "high_absence"
    assert absent["absenteeism_pct"] == "33.33"


def test_cover_plan_overtime_math(factory: Cli) -> None:
    result = factory.ok("sewing-line cover-plan", key="L-1", absent=5)
    assert result["verdict"] == "coverable"
    assert result["remaining"] == 20
    assert result["planned_operator_minutes"] == 12000
    assert result["lost_operator_minutes"] == 2400
    assert result["output_loss_pct"] == "20.00"
    assert result["floaters_needed"] == 5
    assert result["overtime_minutes_each"] == 120
    full = factory.ok("sewing-line cover-plan", key="L-1", absent=0)
    assert full["verdict"] == "full_crew"
    assert full["overtime_minutes_each"] == 0


def test_cover_plan_line_down_and_excess(factory: Cli) -> None:
    down = factory.refused("sewing-line cover-plan", key="L-1", absent=25)
    assert down["verdict"] == "line_down"
    assert down["remaining"] == 0
    excess = factory.refused("sewing-line cover-plan", key="L-1", absent=26)
    assert excess["error"] == "absent_exceeds_operators"
