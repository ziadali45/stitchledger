"""Line-balancing depth: proposed assignment and target simulation."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli

from stitchledger.domain_balancing_optimise import (
    BalancingOperation,
    BalancingOperator,
    propose_assignment,
)


def add_operator(factory: Cli, code: str, grade: str) -> None:
    factory.line_operator(
        operator_code=code, name=f"Operator {code}", skill_grade=grade, efficiency_bp=10000
    )


def test_propose_assignment_oracle() -> None:
    # Hand-computed: SMV 9/5/5, six grade-B operators at full
    # efficiency. Manning gives 1/1/1 (cycles 9/5/5); the greedy then
    # feeds the 9 station (4.5), then each 5 station (2.5), ending
    # 2/2/2 with pitch 4.5 at the first operation. Proportional
    # allocation of six would give 3/2/1 and pitch 5.
    operations = [
        BalancingOperation(seq=1, name="Collar set", grade="B", smv=Decimal(9)),
        BalancingOperation(seq=2, name="Sleeve set", grade="B", smv=Decimal(5)),
        BalancingOperation(seq=3, name="Side seam", grade="B", smv=Decimal(5)),
    ]
    roster = [
        BalancingOperator(code=f"OP-{index}", grade="B", efficiency=Decimal(1))
        for index in range(1, 7)
    ]
    proposal = propose_assignment(operations, roster)
    assert [len(station) for station in proposal.assignments] == [2, 2, 2]
    assert proposal.pitch == Decimal("4.5")
    assert proposal.bottleneck_index == 0
    assert proposal.cycles == (Decimal("4.5"), Decimal("2.5"), Decimal("2.5"))
    assert proposal.idle == ()
    assert proposal.unstaffed == ()


def test_propose_assignment_skill_constraint_oracle() -> None:
    # The A operation can only take the A operator; the D operator
    # is below every operation grade and stays idle, stated.
    operations = [
        BalancingOperation(seq=1, name="Buttonhole", grade="A", smv=Decimal(2)),
        BalancingOperation(seq=2, name="Hem", grade="B", smv=Decimal(6)),
    ]
    roster = [
        BalancingOperator(code="OP-A", grade="A", efficiency=Decimal(1)),
        BalancingOperator(code="OP-B", grade="B", efficiency=Decimal(1)),
        BalancingOperator(code="OP-D", grade="D", efficiency=Decimal(1)),
    ]
    proposal = propose_assignment(operations, roster)
    assert [[op.code for op in station] for station in proposal.assignments] == [
        ["OP-A"],
        ["OP-B"],
    ]
    assert proposal.pitch == Decimal(6)
    assert proposal.bottleneck_index == 1
    assert [(op.code, reason) for op, reason in proposal.idle] == [
        ("OP-D", "grade_below_all_operations")
    ]


def test_line_balance_optimisation_and_target(factory: Cli) -> None:
    factory.style("ST-200", name="Shirt", category="woven_top", smv_minutes="19")
    for seq, name, smv in ((1, "Collar set", "9"), (2, "Sleeve set", "5"), (3, "Side seam", "5")):
        factory.create(
            "operation", style_id="ST-200", seq=seq, name=name, machine="single_needle",
            smv_minutes=smv,
        )
    for index in range(1, 7):
        add_operator(factory, f"OP-{index}", "B")
    # Roster supplies the headcount; target 160/shift at full
    # efficiency needs pitch 3, so ceil(9/3)/ceil(5/3)/ceil(5/3).
    payload = factory.ok(
        "style line-balance", key="ST-200", line_id="L-1", target_output=160
    )
    assert payload["operators"] == 6
    assert [row["operators"] for row in payload["rows"]] == [3, 2, 1]
    optimisation = payload["optimisation"]
    assert optimisation["heuristic"] is True
    assert optimisation["pitch_minutes_before"] == "5.0000"
    assert optimisation["pitch_minutes_after"] == "4.5000"
    assert optimisation["pitch_improvement_pct"] == "10.00"
    assert optimisation["balance_efficiency_before_pct"] == "63.33"
    assert optimisation["balance_efficiency_after_pct"] == "70.37"
    assert optimisation["bottleneck_operation"] == "Collar set"
    assert [len(row["operators"]) for row in optimisation["rows"]] == [2, 2, 2]
    assert optimisation["idle_operators"] == []
    # Manning takes OP-1/OP-2/OP-3 in SMV order, then OP-4 joins the
    # collar station and OP-5/OP-6 the 5-SMV stations, which run at
    # cycle 2.5 against pitch 4.5: 55.56% utilised.
    assert [row["operators"] for row in optimisation["rows"]] == [
        ["OP-1", "OP-4"],
        ["OP-2", "OP-5"],
        ["OP-3", "OP-6"],
    ]
    assert [row["operator"] for row in optimisation["underloaded_operators"]] == [
        "OP-2",
        "OP-5",
        "OP-3",
        "OP-6",
    ]
    assert {row["utilisation_pct"] for row in optimisation["underloaded_operators"]} == {"55.56"}
    simulation = payload["target_simulation"]
    assert simulation["required_pitch_minutes"] == "3.0000"
    assert [row["operators_needed"] for row in simulation["rows"]] == [3, 2, 2]
    assert simulation["total_operators_needed"] == 7
    assert simulation["delta_operators"] == 1
    assert simulation["bottleneck_operation"] == "Collar set"
    assert simulation["output_at_needed_per_shift"] == "160.00"
    pool = {row["grade_at_or_above"]: row for row in simulation["grade_pool_check"]}
    assert pool["B"]["operators_needed"] == 7
    assert pool["B"]["active_operators"] == 6
    assert pool["B"]["shortfall"] == 1
    assert pool["A"]["shortfall"] == 0


def test_line_balance_skill_constraint_cost_stated(factory: Cli) -> None:
    # Seeded Join shoulders 2.5 / Hem 10 (both B) plus an A
    # operation; one A, two B and one D operator. The A operator is
    # consumed by the A operation and the D operator cannot staff
    # anything, so the proposed pitch is worse than the unconstrained
    # proportional baseline -- stated, not hidden.
    factory.create(
        "operation", seq=3, name="Buttonhole", machine="buttonhole", smv_minutes="1.0",
        grade="A",
    )
    add_operator(factory, "OP-A", "A")
    add_operator(factory, "OP-B1", "B")
    add_operator(factory, "OP-B2", "B")
    add_operator(factory, "OP-D", "D")
    payload = factory.ok("style line-balance", key="ST-100", operators=4, line_id="L-1")
    optimisation = payload["optimisation"]
    assigned = {row["operation"]: row["operators"] for row in optimisation["rows"]}
    assert assigned == {
        "Join shoulders": ["OP-B2"],
        "Hem": ["OP-B1"],
        "Buttonhole": ["OP-A"],
    }
    assert optimisation["idle_operators"] == [
        {"operator": "OP-D", "grade": "D", "reason": "grade_below_all_operations"}
    ]
    assert optimisation["bottleneck_operation"] == "Hem"
    assert optimisation["pitch_minutes_after"] == "10.0000"
    assert optimisation["pitch_improvement_pct"] == "-200.00"
    assert optimisation["unstaffed_operations"] == []


def test_line_balance_target_without_line(factory: Cli) -> None:
    # Seeded 2.5 + 10 SMV; 960/shift over 480 minutes needs pitch
    # 0.5 and exactly the 25 stated operators, split 5/20.
    payload = factory.ok(
        "style line-balance", key="ST-100", operators=25, target_output=960
    )
    assert "optimisation" not in payload
    simulation = payload["target_simulation"]
    assert [row["operators_needed"] for row in simulation["rows"]] == [5, 20]
    assert simulation["delta_operators"] == 0
    assert "grade_pool_check" not in simulation


def test_line_balance_depth_refusals(factory: Cli) -> None:
    factory.refused(
        "style line-balance", key="ST-100", line_id="L-1", error="no_active_operators"
    )
    add_operator(factory, "OP-1", "B")
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        line_id="L-1",
        error="operator_count_mismatch",
    )
    factory.refused(
        "style line-balance", key="ST-100", expect=2, error="operators_required"
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        target_output=0,
        expect=2,
        error="out_of_range",
    )
    factory.refused(
        "style line-balance",
        key="ST-100",
        operators=25,
        target_output=960,
        efficiency_bp=0,
        error="zero_efficiency",
    )
