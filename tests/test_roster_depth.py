"""Roster optimisation depth: exact overtime/shortfall, oracle-checked."""

from __future__ import annotations

import random
from functools import cache

import pytest
from tests.conftest import Cli

from stitchledger.domain_attendance_roster import (
    RosterLine,
    RosterOperator,
    RosterTerms,
    grade_bands,
    roster_optimisation,
)
from stitchledger.errors import StitchError


def _line(cli: Cli, code: str, operators: int) -> None:
    cli.create("sewing-line", code, name=f"Line {code}", operators=operators)


def _operator(cli: Cli, code: str, line: str, grade: str, status: str = "active") -> None:
    row = cli.create(
        "line-operator",
        operator_code=code,
        name=f"Operator {code}",
        line_id=line,
        skill_grade=grade,
        efficiency_bp=9000,
    )
    if status != "active":
        cli.ok("line-operator transition", key=str(row["id"]), to=status)


def _plan(cli: Cli, **terms: object) -> dict:
    terms.setdefault("overtime_cost_cents", 300)
    terms.setdefault("shortfall_penalty_cents", 1000)
    code, payload, stderr = cli.run("people skill-matrix", optimise=True, **terms)
    assert code in (0, 1), f"{code}: {payload} {stderr}"
    assert isinstance(payload, dict)
    return payload["optimisation"]


def test_overtime_bought_only_when_cheaper_than_shortfall(cli: Cli) -> None:
    _line(cli, "L-1", 1)
    _operator(cli, "OP-1", "L-1", "A")
    # Two days, one standard shift: one overtime shift at 300 beats a
    # 1000 shortfall; at 1500 the slot is left unfilled instead.
    plan = _plan(cli, days=2, standard_shifts=1, overtime_cap_shifts=1)
    assert (plan["assigned_slots"], plan["shortfall_slots"]) == (2, 0)
    assert (plan["overtime_shifts"], plan["overtime_minutes"]) == (1, 480)
    assert plan["objective_cents"] == 300
    assert plan["optimised_verdict"] == "covered"
    dear = _plan(cli, days=2, standard_shifts=1, overtime_cap_shifts=1, overtime_cost_cents=1500)
    assert (dear["assigned_slots"], dear["shortfall_slots"], dear["overtime_shifts"]) == (1, 1, 0)
    assert dear["objective_cents"] == 1000
    # The cap binds on a third day however cheap overtime is.
    capped = _plan(cli, days=3, standard_shifts=1, overtime_cap_shifts=1)
    assert (capped["assigned_slots"], capped["shortfall_slots"]) == (2, 1)
    assert capped["objective_cents"] == 300 + 1000
    # A rest day binds the same way, with no overtime spent at all.
    rested = _plan(cli, days=3, standard_shifts=3, overtime_cap_shifts=0, min_rest_days=1)
    assert (rested["assigned_slots"], rested["shortfall_slots"]) == (2, 1)
    assert rested["operators"][0]["rest_days"] == 1
    assert rested["objective_cents"] == 1000


def test_skill_bands_and_absence_shortfall(cli: Cli) -> None:
    _line(cli, "L-1", 2)
    _line(cli, "L-2", 1)
    _operator(cli, "OP-A", "L-1", "A", status="absent")
    _operator(cli, "OP-C", "L-1", "C")
    _operator(cli, "OP-B", "L-2", "B")
    plan = _plan(cli, days=1, standard_shifts=1, overtime_cap_shifts=0)
    # The absent A still shapes L-1's demand (A1 + C1); neither the C
    # nor the B may fill the A slot, so it is the one shortfall.
    assert plan["grade_bands"] == [
        {"line_code": "L-1", "required_grade": "A", "slots_per_shift": 1},
        {"line_code": "L-1", "required_grade": "C", "slots_per_shift": 1},
        {"line_code": "L-2", "required_grade": "B", "slots_per_shift": 1},
    ]
    assert (plan["demand_slots"], plan["assigned_slots"], plan["shortfall_slots"]) == (3, 2, 1)
    assert plan["unfilled_by_grade"] == [
        {"line_code": "L-1", "required_grade": "A", "shortfall_slots": 1}
    ]
    assert plan["objective_cents"] == 1000
    assert all(row["operator_grade"] <= row["required_grade"] for row in plan["assignments"])


def test_transfer_fills_unrostered_line_and_one_shift_per_day(cli: Cli) -> None:
    _line(cli, "L-1", 2)
    _line(cli, "L-2", 1)
    _operator(cli, "OP-A", "L-1", "A")
    _operator(cli, "OP-B", "L-1", "B", status="absent")
    _operator(cli, "OP-C", "L-1", "C")
    # L-1's A/B/C roster scales to A1+B1 at two declared; the active C
    # cannot fill the B slot, so it transfers to unrostered L-2's D
    # slot and the B slot is the shortfall.
    plan = _plan(cli, days=1, standard_shifts=1, overtime_cap_shifts=0)
    assert (plan["demand_slots"], plan["assigned_slots"], plan["shortfall_slots"]) == (3, 2, 1)
    moved = [row for row in plan["assignments"] if row["transferred"]]
    assert [(row["operator_code"], row["line_code"]) for row in moved] == [("OP-C", "L-2")]
    # Two shifts in one day still allow each operator only one of them.
    doubled = _plan(cli, days=1, shifts_per_day=2, standard_shifts=1, overtime_cap_shifts=1)
    assert (doubled["demand_slots"], doubled["assigned_slots"]) == (6, 2)
    per_day = {(row["operator_code"], row["day"]) for row in doubled["assignments"]}
    assert len(per_day) == len(doubled["assignments"])


def test_grade_band_scaling_and_base_matrix_unchanged(cli: Cli) -> None:
    _line(cli, "L-1", 3)
    _operator(cli, "OP-A", "L-1", "A")
    _operator(cli, "OP-B", "L-1", "B")
    code, before, _ = cli.run("people skill-matrix")
    assert code == 1 and isinstance(before, dict) and "optimisation" not in before
    plan = _plan(cli, days=1, standard_shifts=1, overtime_cap_shifts=0)
    # A1+B1 roster scaled to three declared: remainder tie gives A2+B1.
    assert plan["grade_bands"] == [
        {"line_code": "L-1", "required_grade": "A", "slots_per_shift": 2},
        {"line_code": "L-1", "required_grade": "B", "slots_per_shift": 1},
    ]
    assert plan["simulation"] is True
    code, after, _ = cli.run("people skill-matrix")
    assert code == 1 and after == before


def test_optimisation_terms_refuse_loudly(cli: Cli) -> None:
    _line(cli, "L-1", 1)
    _operator(cli, "OP-1", "L-1", "A")
    cli.refused(
        "people skill-matrix", expect=2, error="optimisation_terms_without_optimise", days=2
    )
    cli.refused(
        "people skill-matrix",
        expect=2,
        error="optimisation_needs_penalty",
        optimise=True,
        overtime_cost_cents=300,
    )
    cli.refused(
        "people skill-matrix",
        expect=2,
        error="optimisation_needs_overtime_cost",
        optimise=True,
        shortfall_penalty_cents=1000,
    )
    cli.refused(
        "people skill-matrix",
        expect=2,
        error="rest_days_cover_horizon",
        optimise=True,
        days=2,
        min_rest_days=2,
        overtime_cost_cents=300,
        shortfall_penalty_cents=1000,
    )
    cli.refused(
        "people skill-matrix",
        expect=2,
        error="standard_shifts_exceed_horizon",
        optimise=True,
        days=2,
        standard_shifts=3,
        overtime_cost_cents=300,
        shortfall_penalty_cents=1000,
    )


def _brute_objective(
    operators: list[RosterOperator], lines: list[RosterLine], terms: RosterTerms
) -> int:
    """Exhaustive optimum over operator-days, independent of the flow."""
    groups = [
        (day, grade, count)
        for line in lines
        for day in range(1, terms.days + 1)
        for _shift in range(terms.shifts_per_day)
        for grade, count in grade_bands(line).items()
    ]
    op_days = [(index, day) for index in range(len(operators)) for day in range(1, terms.days + 1)]
    cap = min(terms.days - terms.min_rest_days, terms.standard_shifts + terms.overtime_cap_shifts)

    @cache
    def best(step: int, remaining: tuple[int, ...], totals: tuple[int, ...]) -> int:
        if step == len(op_days):
            shortfall = sum(remaining)
            overtime = sum(max(total - terms.standard_shifts, 0) for total in totals)
            return shortfall * terms.shortfall_penalty_cents + overtime * terms.overtime_cost_cents
        index, day = op_days[step]
        options = [best(step + 1, remaining, totals)]
        if totals[index] < cap:
            for group_index, (group_day, grade, _count) in enumerate(groups):
                if group_day != day or not remaining[group_index]:
                    continue
                if operators[index].grade > grade:
                    continue
                next_remaining = list(remaining)
                next_remaining[group_index] -= 1
                next_totals = list(totals)
                next_totals[index] += 1
                options.append(best(step + 1, tuple(next_remaining), tuple(next_totals)))
        return min(options)

    return best(0, tuple(count for _day, _grade, count in groups), (0,) * len(operators))


def test_roster_optimisation_matches_brute_force_oracle() -> None:
    rng = random.Random(20261227)
    for _case in range(60):
        lines = [
            RosterLine(
                code=f"L-{index + 1}",
                declared_operators=rng.randint(1, 2),
                shift_minutes=480,
                grade_counts={grade: rng.randint(0, 2) for grade in "ABCD" if rng.random() < 0.5},
            )
            for index in range(rng.randint(1, 2))
        ]
        operators = [
            RosterOperator(
                code=f"OP-{index + 1}",
                home_line=rng.choice(lines).code,
                grade=rng.choice("ABCD"),
                efficiency_bp=rng.choice((6000, 8000, 10000)),
            )
            for index in range(3)
        ]
        terms = RosterTerms(
            days=2,
            shifts_per_day=rng.randint(1, 2),
            standard_shifts=rng.randint(0, 2),
            overtime_cap_shifts=rng.randint(0, 2),
            min_rest_days=rng.randint(0, 1),
            overtime_cost_cents=rng.choice((100, 700, 2000)),
            shortfall_penalty_cents=rng.choice((500, 1000)),
        )
        plan = roster_optimisation(operators, lines, terms)
        assert plan["objective_cents"] == _brute_objective(operators, lines, terms), plan
        assert plan["assigned_slots"] + plan["shortfall_slots"] == plan["demand_slots"]
        seen: set[tuple[str, int]] = set()
        for row in plan["assignments"]:
            assert row["operator_grade"] <= row["required_grade"]
            assert (row["operator_code"], row["day"]) not in seen
            seen.add((row["operator_code"], row["day"]))
        for row in plan["operators"]:
            assert row["assigned_shifts"] <= terms.days - terms.min_rest_days
            assert row["overtime_shifts"] <= terms.overtime_cap_shifts
            assert row["rest_days"] >= terms.min_rest_days


def test_roster_optimisation_refuses_beyond_exact_bound() -> None:
    terms = RosterTerms(1, 1, 1, 0, 0, 300, 1000)
    with pytest.raises(StitchError) as caught:
        roster_optimisation([], [RosterLine("L-1", 2001, 480, {})], terms)
    assert caught.value.code == "optimisation_too_large"
    assert caught.value.exit_code == 2
