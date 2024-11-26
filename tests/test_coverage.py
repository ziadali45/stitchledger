"""Skill coverage, cross-training and absence-risk outcomes."""

from __future__ import annotations

import pytest
from tests.conftest import Cli


def certify(
    factory: Cli,
    code: str,
    operator: str,
    skill: str,
    level: str = "basic",
    expiry: str = "2027-01-01",
    issued: str = "2026-01-01",
) -> None:
    factory.create(
        "operator-certification",
        code,
        operator_code=operator,
        skill=skill,
        level=level,
        issued_date=issued,
        expiry_date=expiry,
    )


def operator(factory: Cli, code: str, grade: str) -> dict:
    return factory.create(
        "line-operator",
        line_id="L-1",
        operator_code=code,
        name=f"Operator {code}",
        skill_grade=grade,
    )


def seeded_coverage(factory: Cli) -> None:
    certify(factory, "CERT-1", "OP-1", "sewing", "advanced")
    certify(factory, "CERT-2", "OP-2", "sewing")
    certify(factory, "CERT-3", "OP-3", "sewing", "intermediate")
    certify(factory, "CERT-4", "OP-4", "overlock", "advanced", expiry="2026-05-01")
    certify(factory, "CERT-5", "OP-5", "flatlock")
    certify(factory, "CERT-6", "OP-6", "flatlock")
    # Expired and revoked certificates are not depth.
    certify(factory, "CERT-7", "OP-7", "quality", expiry="2026-01-01", issued="2025-01-01")
    certify(factory, "CERT-8", "OP-8", "cutting")
    factory.ok("operator-certification transition", key="CERT-8", to="revoked")


def test_skill_coverage_board(factory: Cli) -> None:
    seeded_coverage(factory)
    skill_coverage_payload = factory.negative("people skill-coverage", as_of="2026-03-31")
    assert skill_coverage_payload["verdict"] == "single_point_present"
    assert skill_coverage_payload["skills"] == 6
    assert skill_coverage_payload["single_point_skills"] == [
        "overlock",
        "quality",
        "cutting",
        "pressing",
    ]
    assert skill_coverage_payload["thin_skills"] == ["flatlock"]
    assert skill_coverage_payload["expiring_soon"] == 1
    by_skill = {row["skill"]: row for row in skill_coverage_payload["rows"]}
    assert by_skill["sewing"]["operators"] == 3
    assert by_skill["sewing"]["advanced"] == 1
    assert by_skill["sewing"]["state"] == "covered"
    assert by_skill["overlock"]["operators"] == 1
    assert by_skill["overlock"]["expiring_soon"] == 1
    assert by_skill["quality"]["operators"] == 0
    assert by_skill["cutting"]["operators"] == 0
    assert by_skill["flatlock"]["state"] == "thin"
    # Worst depth first.
    assert skill_coverage_payload["rows"][0]["operators"] == 0
    assert skill_coverage_payload["rows"][-1]["skill"] == "sewing"


def test_skill_coverage_all_covered(factory: Cli) -> None:
    skills = ("sewing", "overlock", "flatlock", "quality", "cutting", "pressing")
    for index, skill in enumerate(skills):
        for bench in range(3):
            certify(factory, f"CERT-{index}-{bench}", f"OP-{index}-{bench}", skill)
    skill_coverage_payload = factory.ok("people skill-coverage", as_of="2026-03-31")
    assert skill_coverage_payload["verdict"] == "covered"
    assert skill_coverage_payload["single_point_skills"] == []
    assert skill_coverage_payload["thin_skills"] == []


def test_cross_training_plan_names_candidates(factory: Cli) -> None:
    operator(factory, "OP-A", "A")
    operator(factory, "OP-B", "B")
    operator(factory, "OP-C", "C")
    certify(factory, "CERT-1", "OP-A", "sewing", "advanced")
    cross_training_payload = factory.negative(
        "people cross-training", as_of="2026-03-31", target_per_skill=2
    )
    assert cross_training_payload["verdict"] == "training_needed"
    assert cross_training_payload["skills_below_target"] == 6
    # Sewing deficit 1; five other skills deficit 2 each: total 11.
    assert cross_training_payload["total_deficit"] == 11
    assert cross_training_payload["unfillable"] == 0
    by_skill = {row["skill"]: row for row in cross_training_payload["rows"]}
    # OP-A already certified sewing; OP-C is grade C, not a candidate.
    assert by_skill["sewing"]["candidates"] == ["OP-B"]
    assert by_skill["cutting"]["candidates"] == ["OP-A", "OP-B"]
    assert cross_training_payload["rows"][0]["deficit"] == 2
    assert cross_training_payload["rows"][-1]["skill"] == "sewing"


def test_cross_training_roster_cannot_fill(factory: Cli) -> None:
    cross_training_payload = factory.negative("people cross-training", as_of="2026-03-31")
    assert cross_training_payload["verdict"] == "roster_cannot_fill"
    assert cross_training_payload["target_per_skill"] == 3
    assert cross_training_payload["total_deficit"] == 18
    assert cross_training_payload["unfillable"] == 18


def test_cross_training_depth_met(factory: Cli) -> None:
    skills = ("sewing", "overlock", "flatlock", "quality", "cutting", "pressing")
    for index, skill in enumerate(skills):
        certify(factory, f"CERT-{index}", f"OP-{index}", skill)
    cross_training_payload = factory.ok(
        "people cross-training", as_of="2026-03-31", target_per_skill=1
    )
    assert cross_training_payload["verdict"] == "depth_met"
    assert cross_training_payload["rows"] == []
    assert cross_training_payload["total_deficit"] == 0


def entry(factory: Cli, entry_date: str, present: int, produced: int = 500) -> None:
    factory.create(
        "production-entry",
        line_id="L-1",
        po_id="PO-1",
        entry_date=entry_date,
        hour=9,
        produced=produced,
        operators_present=present,
    )


def test_absence_risk_high(factory: Cli) -> None:
    row = operator(factory, "OP-X", "B")
    factory.ok("line-operator transition", key=str(row["id"]), to="absent")
    entry(factory, "2026-03-30", 20)
    entry(factory, "2026-03-31", 20)
    absence_risk_payload = factory.negative("people absence-risk", as_of="2026-03-31")
    assert absence_risk_payload["verdict"] == "absence_risk_present"
    assert absence_risk_payload["at_risk_lines"] == ["L-1"]
    (row,) = absence_risk_payload["rows"]
    assert row["staffed_operators"] == 25
    assert row["entry_hours"] == 2
    assert row["present_hours"] == 40
    assert row["expected_hours"] == 50
    assert row["attendance_rate_pct"] == "80.00"
    assert row["absent_operators"] == 1
    assert row["state"] == "high_absence"


@pytest.mark.parametrize(
    ("present", "rate", "state", "verdict"),
    [
        ((23, 24), "94.00", "watch", "watch"),
        ((24, 25), "98.00", "staffed", "staffed"),
        ((25, 25), "100.00", "staffed", "staffed"),
    ],
)
def test_absence_risk_bands(
    factory: Cli, present: tuple[int, int], rate: str, state: str, verdict: str
) -> None:
    entry(factory, "2026-03-30", present[0])
    entry(factory, "2026-03-31", present[1])
    if verdict == "watch":
        absence_risk_payload = factory.negative("people absence-risk", as_of="2026-03-31")
    else:
        absence_risk_payload = factory.ok("people absence-risk", as_of="2026-03-31")
    assert absence_risk_payload["verdict"] == verdict
    (absence_risk_row,) = absence_risk_payload["rows"]
    assert absence_risk_row["attendance_rate_pct"] == rate
    assert absence_risk_row["state"] == state


def test_absence_risk_no_entries_and_window(factory: Cli) -> None:
    entry(factory, "2026-02-01", 10)
    absence_risk_payload = factory.ok("people absence-risk", as_of="2026-03-31")
    (row,) = absence_risk_payload["rows"]
    # The February entry is outside the thirty-day window.
    assert row["entry_hours"] == 0
    assert row["state"] == "no_entries"
    assert absence_risk_payload["since"] == "2026-03-01"
    wider = factory.negative("people absence-risk", as_of="2026-03-31", window_days=90)
    (row,) = wider["rows"]
    assert row["entry_hours"] == 1
    assert row["attendance_rate_pct"] == "40.00"
    assert wider["verdict"] == "absence_risk_present"


def test_coverage_reports(factory: Cli) -> None:
    seeded_coverage(factory)
    operator(factory, "OP-A", "A")
    operator(factory, "OP-B", "B")
    entry(factory, "2026-03-30", 20, produced=500)
    entry(factory, "2026-03-31", 24, produced=600)
    by_grade = factory.ok("report run", name="operators-by-grade-line", as_of="2026-03-31")
    assert [
        (
            coverage_reports_row["line"],
            coverage_reports_row["skill_grade"],
            coverage_reports_row["status"],
            coverage_reports_row["operators"],
        )
        for coverage_reports_row in by_grade["rows"]
    ] == [("L-1", "A", "active", 1), ("L-1", "B", "active", 1)]
    attendance = factory.ok("report run", name="attendance-by-line-month", as_of="2026-03-31")
    (coverage_reports_row,) = attendance["rows"]
    assert coverage_reports_row["line"] == "L-1"
    assert coverage_reports_row["month"] == "2026-03"
    assert coverage_reports_row["entry_hours"] == 2
    assert coverage_reports_row["avg_present"] == 22.0
    assert coverage_reports_row["staffed"] == 25
    assert coverage_reports_row["produced"] == 1100
    coverage = factory.ok("report run", name="skill-coverage-by-skill", as_of="2026-03-31")
    assert [
        (
            coverage_reports_row["skill"],
            coverage_reports_row["operators"],
            coverage_reports_row["advanced"],
            coverage_reports_row["expiring_soon"],
        )
        for coverage_reports_row in coverage["rows"]
    ] == [("overlock", 1, 1, 1), ("flatlock", 2, 0, 0), ("sewing", 3, 1, 0)]
