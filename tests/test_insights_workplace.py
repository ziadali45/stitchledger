"""Workplace reports over seeded crew, safety and meter data."""

from __future__ import annotations

from tests.conftest import Cli, produce

from stitchledger.insights_workplace import WORKPLACE_REPORTS


def rows(factory: Cli, name: str, as_of: str = "2026-03-31") -> list[dict]:
    return factory.ok("report run", name=name, as_of=as_of, limit=50)["rows"]


def seed_crew(factory: Cli) -> None:
    factory.line_operator(operator_code="OP-01", name="Mona", skill_grade="A",
                          efficiency_bp=9200)
    factory.line_operator(operator_code="OP-02", name="Sara", skill_grade="B",
                          efficiency_bp=8400)
    absent = factory.line_operator(operator_code="OP-03", name="Hana",
                                   skill_grade="A", efficiency_bp=8800)
    factory.ok("line-operator transition", key=str(absent["id"]), to="absent")
    factory.operator_certification("OC-1", operator_code="OP-01", skill="sewing",
                                   level="advanced", expiry_date="2026-06-15")
    factory.operator_certification("OC-2", operator_code="OP-02", skill="overlock",
                                   level="basic", expiry_date="2026-04-10")
    factory.operator_certification("OC-3", operator_code="OP-01", skill="quality",
                                   level="intermediate", expiry_date="2027-01-01")
    factory.operator_certification("OC-4", operator_code="OP-03", skill="pressing",
                                   level="basic", expiry_date="2026-02-01")
    produce(factory, 500, defects=10)
    produce(factory, 300, hour=10, defects=5)


def test_workplace_report_names_are_distinct() -> None:
    names = [report.name for report in WORKPLACE_REPORTS]
    assert len(names) == len(set(names))


def test_crew_grade_depth_and_roster_gap(factory: Cli) -> None:
    seed_crew(factory)
    assert rows(factory, "crew-line-grade-depth") == [
        { "line": "L-1", "operators": 3, "grade_a": 2, "grade_b": 1,
          "grade_c_plus": 0, "absent": 1, "mean_efficiency_bp": "8800" }
    ]
    assert rows(factory, "crew-line-roster-gap") == [
        { "line": "L-1", "planned_operators": 25, "active_roster": 2,
          "gap": 23, "fill_pct": "8.00" }
    ]
    assert rows(factory, "crew-production-presence") == [
        { "line": "L-1", "entries": 2, "produced": 800, "defects": 15,
          "present_total": 50, "pieces_per_present": "16.00" }
    ]


def test_crew_certification_wave_mix_and_horizon(factory: Cli) -> None:
    seed_crew(factory)
    assert rows(factory, "crew-cert-expiry-wave") == [
        {"expiry_month": "2026-04", "certifications": 1, "operators": 1},
        {"expiry_month": "2026-06", "certifications": 1, "operators": 1},
        {"expiry_month": "2027-01", "certifications": 1, "operators": 1},
    ]
    mix = rows(factory, "crew-cert-skill-level-mix")
    assert len(mix) == 4
    assert all(row["certifications"] == 1 and row["share_pct"] == "25.00" for row in mix)
    assert rows(factory, "crew-cert-level-horizon") == [
        {"level": "advanced", "active": 1, "expiring_90d": 1, "lapsed": 0},
        {"level": "basic", "active": 2, "expiring_90d": 1, "lapsed": 1},
        {"level": "intermediate", "active": 1, "expiring_90d": 0, "lapsed": 0},
    ]
