"""Workforce mode of people cross-training: pipeline vs skill demand."""

from __future__ import annotations

from tests.conftest import Cli, certify_operator

AS_OF = "2026-03-31"


def _operator(factory: Cli, code: str, grade: str) -> None:
    factory.line_operator(operator_code=code, name=f"Operator {code}", skill_grade=grade)


def _cert(factory: Cli, code: str, operator: str, skill: str, expiry: str) -> None:
    certify_operator(factory, code, operator, skill, "basic", "2026-01-01", expiry)


def _seeded(factory: Cli) -> None:
    for code, grade in (("OP-A", "A"), ("OP-B", "B"), ("OP-C", "B"), ("OP-D", "C"), ("OP-E", "A")):
        _operator(factory, code, grade)
    _cert(factory, "CERT-1", "OP-A", "sewing", "2027-01-01")
    # Expires 2026-04-13: depth in weeks 0-1, gone from week 2.
    _cert(factory, "CERT-2", "OP-B", "sewing", "2026-04-13")
    _cert(factory, "CERT-3", "OP-E", "overlock", "2027-01-01")
    # Certified but not rostered: named, never counted as supply.
    _cert(factory, "CERT-4", "OP-X", "cutting", "2027-01-01")


def _plan(factory: Cli, **fields: object) -> dict:
    return factory.negative(
        "people cross-training",
        as_of=AS_OF,
        mode="workforce",
        target_per_skill=0,
        demand="sewing:3,overlock:2,cutting:1",
        horizon_weeks=6,
        trainer_capacity=1,
        training_weeks=2,
        hires_per_week=1,
        hire_lead_weeks=3,
        training_cost_cents=1000,
        hire_cost_cents=5000,
        **fields,
    )


def test_pipeline_closes_gap_exactly(factory: Cli) -> None:
    _seeded(factory)
    payload = _plan(factory)
    # Hand oracle. Base depth: sewing [2,2,1,1,1,1] (expiry cliff),
    # overlock [1]*6, cutting [0]*6. Week 0 training goes to the
    # largest projected gap at week 2 (sewing 2), best candidate
    # OP-E; week 0 hire to cutting (tie at gap 1, name first),
    # productive week 3. Week 1 training to overlock (tie with
    # sewing, name first), candidate OP-A, productive week 3;
    # week 1 hire to sewing, productive week 4. Then no gap remains
    # projected, so the pipeline stops: 2 trainees, 2 hires.
    assert payload["verdict"] == "workforce_plan_closes"
    assert payload["mode"] == "workforce"
    assert payload["total_demand"] == 6
    assert payload["total_certified_now"] == 3
    assert payload["trainees"] == 2
    assert payload["hires"] == 2
    assert payload["total_cost_cents"] == 2 * 1000 + 2 * 5000
    assert payload["operator_weeks_short"] == 4 + 3 + 3
    assert payload["skills_short"] == ["sewing", "cutting", "overlock"]
    assert payload["skills_unclosed"] == []
    assert payload["worst_skill"] == "sewing"
    by_skill = {row["skill"]: row for row in payload["rows"]}
    sewing = by_skill["sewing"]
    assert sewing["supply_by_week"] == [2, 2, 2, 2, 3, 3]
    assert sewing["gap_by_week"] == [1, 1, 1, 1, 0, 0]
    assert sewing["closure_week"] == 4
    assert sewing["expiring_during_horizon"] == 1
    assert sewing["trainees"] == [{"operator": "OP-E", "start_week": 0, "productive_week": 2}]
    assert sewing["hire_start_weeks"] == [1]
    overlock = by_skill["overlock"]
    assert overlock["supply_by_week"] == [1, 1, 1, 2, 2, 2]
    assert overlock["closure_week"] == 3
    assert overlock["trainees"] == [{"operator": "OP-A", "start_week": 1, "productive_week": 3}]
    cutting = by_skill["cutting"]
    assert cutting["certified_now"] == 0
    assert cutting["certified_not_rostered"] == 1
    assert cutting["supply_by_week"] == [0, 0, 0, 1, 1, 1]
    assert cutting["hire_start_weeks"] == [0]
    # Unnamed skills demand the target (0 here) and stay clear.
    assert by_skill["pressing"]["demand"] == 0
    assert by_skill["pressing"]["closure_week"] == 0
    # A plan writes nothing: it repeats identically.
    assert _plan(factory) == payload


def test_unclosed_gap_is_reported_not_scheduled_beyond_horizon(factory: Cli) -> None:
    payload = factory.negative(
        "people cross-training",
        as_of=AS_OF,
        mode="workforce",
        target_per_skill=0,
        demand="sewing:2",
        horizon_weeks=3,
        trainer_capacity=1,
        training_weeks=2,
        hires_per_week=0,
    )
    assert payload["verdict"] == "workforce_gap_unclosed"
    assert payload["skills_unclosed"] == ["sewing"]
    assert payload["trainees"] == 0 and payload["hires"] == 0
    row = payload["rows"][0]
    assert row["skill"] == "sewing"
    assert row["gap_by_week"] == [2, 2, 2]
    assert row["operator_weeks_short"] == 6
    assert row["closure_week"] is None
    assert row["first_short_week"] == 0


def test_covered_and_immediate_hire(factory: Cli) -> None:
    _operator(factory, "OP-A", "A")
    _cert(factory, "CERT-1", "OP-A", "sewing", "2027-01-01")
    payload = factory.ok(
        "people cross-training",
        as_of=AS_OF,
        mode="workforce",
        target_per_skill=0,
        demand="sewing:1",
        horizon_weeks=4,
    )
    assert payload["verdict"] == "workforce_covered"
    assert payload["operator_weeks_short"] == 0
    assert payload["worst_skill"] is None
    # A zero-lead hire is productive the week it is placed.
    hired = factory.ok(
        "people cross-training",
        as_of=AS_OF,
        mode="workforce",
        target_per_skill=0,
        demand="sewing:2",
        horizon_weeks=4,
        trainer_capacity=0,
        hires_per_week=1,
        hire_lead_weeks=0,
    )
    assert hired["verdict"] == "workforce_covered"
    assert hired["hires"] == 1
    sewing = next(row for row in hired["rows"] if row["skill"] == "sewing")
    assert sewing["supply_by_week"] == [2, 2, 2, 2]


def test_default_mode_is_cross_training_unchanged(factory: Cli) -> None:
    _operator(factory, "OP-A", "A")
    _cert(factory, "CERT-1", "OP-A", "sewing", "2027-01-01")
    payload = factory.negative("people cross-training", as_of=AS_OF, target_per_skill=1)
    assert payload["verdict"] == "training_needed"
    assert "mode" not in payload
    assert payload["total_deficit"] == 5


def test_workforce_refusals(factory: Cli) -> None:
    base = {"as_of": AS_OF, "mode": "workforce", "target_per_skill": 0}
    for fields, code, expect in (
        ({"mode": "guess"}, "bad_requirement", 1),
        ({"demand": "welding:2"}, "bad_requirement", 1),
        ({"demand": "sewing:1,sewing:2"}, "bad_requirement", 1),
        ({"demand": "sewing"}, "bad_requirement", 1),
        ({"demand": "sewing:-1"}, "out_of_range", 2),
        ({"horizon_weeks": 0}, "out_of_range", 2),
        ({"training_weeks": 0}, "out_of_range", 2),
        ({"hire_cost_cents": -1}, "out_of_range", 2),
    ):
        factory.refused("people cross-training", expect=expect, error=code, **{**base, **fields})
    # Workforce parameters in the default mode refuse, not ignore.
    factory.refused(
        "people cross-training", expect=1, error="bad_requirement", as_of=AS_OF, demand="sewing:2"
    )
