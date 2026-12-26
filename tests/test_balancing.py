"""Line balancing, skill coverage and overtime outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def add_operator(factory: Cli, code: str, grade: str, efficiency: int = 8000) -> None:
    factory.line_operator(
        operator_code=code, name=f"Operator {code}", skill_grade=grade, efficiency_bp=efficiency
    )


def test_line_balance_exact_allocation(factory: Cli) -> None:
    # Seeded bulletin: 2.5 + 10 SMV. 25 operators split 5/20, pitch 0.5.
    line_balance_result = factory.ok("style line-balance", key="ST-100", operators=25)
    assert line_balance_result["total_smv"] == "12.5"
    assert [row["operators"] for row in line_balance_result["rows"]] == [5, 20]
    assert line_balance_result["pitch_minutes"] == "0.5000"
    assert line_balance_result["balance_efficiency_pct"] == "100.00"
    assert line_balance_result["hourly_output"] == "120.00"
    assert line_balance_result["daily_output"] == "960.00"
    assert line_balance_result["unmanned_operations"] == []


def test_line_balance_efficiency_and_bottleneck(factory: Cli) -> None:
    factory.create(
        "operation", seq=3, name="Buttonhole", machine="buttonhole", smv_minutes="1.0", grade="A"
    )
    line_balance_result = factory.ok(
        "style line-balance", key="ST-100", operators=10, efficiency_bp=8000
    )
    assert sum(row["operators"] for row in line_balance_result["rows"]) == 10
    # Weights 2.5/10/1 of 13.5: largest remainder gives 2/7/1.
    assert [row["operators"] for row in line_balance_result["rows"]] == [2, 7, 1]
    assert line_balance_result["bottleneck"]["operation"] == "Hem"
    assert line_balance_result["pitch_minutes"] == "1.4286"
    assert line_balance_result["hourly_output"] == "33.60"
    assert line_balance_result["daily_output"] == "268.80"


def test_line_balance_unmanned_operation_named(factory: Cli) -> None:
    line_balance_result = factory.ok("style line-balance", key="ST-100", operators=1)
    assert sum(row["operators"] for row in line_balance_result["rows"]) == 1
    assert line_balance_result["unmanned_operations"] == ["Join shoulders"]
    assert line_balance_result["bottleneck"]["operation"] == "Hem"


def test_skill_matrix_counts(factory: Cli) -> None:
    add_operator(factory, "OP-1", "A", 9000)
    add_operator(factory, "OP-2", "B", 8000)
    add_operator(factory, "OP-3", "B", 7000)
    factory.ok("line-operator transition", key=3, to="absent")
    matrix = factory.ok("sewing-line skill-matrix", key="L-1")
    assert matrix["declared_operators"] == 25
    assert matrix["registered"] == 3
    assert matrix["active"] == 2
    assert matrix["grades"]["A"] == {"operators": 1, "active": 1, "avg_efficiency_bp": 9000}
    assert matrix["grades"]["B"]["active"] == 1
    assert matrix["grades"]["B"]["avg_efficiency_bp"] == 8000
    assert matrix["grades"]["D"]["operators"] == 0


def test_skill_matrix_average_rounds_half_up(factory: Cli) -> None:
    add_operator(factory, "OP-1", "A", 8000)
    add_operator(factory, "OP-2", "A", 8001)
    matrix = factory.ok("sewing-line skill-matrix", key="L-1")
    # Exact mean 8000.5 rounds half-up, never banked to 8000.
    assert matrix["grades"]["A"]["avg_efficiency_bp"] == 8001


def test_skill_gaps_staffed_and_gap(factory: Cli) -> None:
    # Seeded operations are both grade B.
    add_operator(factory, "OP-1", "A")
    skill_gaps_payload = factory.negative("sewing-line skill-gaps", key="L-1", style_id="ST-100")
    assert skill_gaps_payload["verdict"] == "gap"
    assert skill_gaps_payload["staffed"] == 1
    assert len(skill_gaps_payload["gaps"]) == 1
    add_operator(factory, "OP-2", "C")
    # A C operator cannot staff a B operation; the gap remains.
    skill_gaps_payload = factory.negative("sewing-line skill-gaps", key="L-1", style_id="ST-100")
    add_operator(factory, "OP-3", "B")
    staffed = factory.ok("sewing-line skill-gaps", key="L-1", style_id="ST-100")
    assert staffed["verdict"] == "staffed"
    assert staffed["staffed"] == 2
    assert staffed["spare_operators"] == ["OP-2"]
    grades = {row["operation"]: row["operator_grade"] for row in staffed["assignments"]}
    assert grades == {"Join shoulders": "B", "Hem": "A"}


def test_overtime_plan(factory: Cli) -> None:
    # Line declares 25 operators / 480 minutes; pitch 0.5 -> 120/hour.
    plan = factory.ok("sewing-line overtime-plan", key="L-1", style_id="ST-100", extra_minutes=120)
    assert plan["pitch_minutes"] == "0.5000"
    assert plan["extra_pieces"] == "240.00"
    assert plan["operator_minutes"] == 3000
    assert plan["daily_output_with_overtime"] == "1200.00"
    overtime_plan_refused = factory.refused(
        "sewing-line overtime-plan", key="L-1", style_id="ST-100", extra_minutes=0, expect=2
    )
    assert overtime_plan_refused["error"] == "out_of_range"


def test_line_rebalance_staffed_at_current_output(factory: Cli) -> None:
    # Seeded bulletin 2.5 + 10 SMV on 25 declared operators: pitch
    # 0.5, output at 80% efficiency is 96/hour. Target 96 needs
    # pitch 0.5, operators ceil(2.5/0.5)=5 and ceil(10/0.5)=20.
    payload = factory.ok(
        "style line-rebalance", key="ST-100", line_id="L-1", target_hourly_output=96
    )
    assert payload["verdict"] == "staffed_for_target"
    assert payload["required_pitch_minutes"] == "0.5000"
    assert payload["current_hourly_output"] == "96.00"
    assert payload["declared_operators"] == 25
    assert payload["total_required_operators"] == 25
    assert payload["shortfall_operators"] == 0
    assert [row["current_operators"] for row in payload["rows"]] == [5, 20]
    assert [row["required_operators"] for row in payload["rows"]] == [5, 20]
    assert [row["delta_operators"] for row in payload["rows"]] == [0, 0]


def test_line_rebalance_shortfall_for_higher_target(factory: Cli) -> None:
    # Target 120/hour at 80% needs pitch 0.4: ceil(2.5/0.4)=7 and
    # ceil(10/0.4)=25, total 32 against 25 declared, shortfall 7.
    payload = factory.negative(
        "style line-rebalance", key="ST-100", line_id="L-1", target_hourly_output=120
    )
    assert payload["verdict"] == "rebalance_needed"
    assert payload["required_pitch_minutes"] == "0.4000"
    assert payload["total_required_operators"] == 32
    assert payload["shortfall_operators"] == 7
    assert payload["surplus_operators"] == 0
    assert [row["required_operators"] for row in payload["rows"]] == [7, 25]
    assert [row["delta_operators"] for row in payload["rows"]] == [2, 5]
    assert payload["bottleneck_operation"] == "Hem"
    assert payload["bottleneck_cycle_minutes"] == "0.4000"


def test_line_rebalance_surplus_at_lower_target(factory: Cli) -> None:
    # Target 48/hour needs pitch 1.0: ceil(2.5)=3 and ceil(10)=10.
    payload = factory.ok(
        "style line-rebalance", key="ST-100", line_id="L-1", target_hourly_output=48
    )
    assert payload["verdict"] == "staffed_for_target"
    assert payload["total_required_operators"] == 13
    assert payload["surplus_operators"] == 12
    assert [row["delta_operators"] for row in payload["rows"]] == [-2, -10]


def test_line_rebalance_refusals(factory: Cli) -> None:
    factory.refused(
        "style line-rebalance",
        key="ST-100",
        line_id="L-1",
        target_hourly_output=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "style line-rebalance",
        key="ST-100",
        line_id="L-1",
        target_hourly_output=96,
        efficiency_bp=0,
        error="zero_efficiency",
    )
