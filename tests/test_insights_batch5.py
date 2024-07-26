"""Fifth insight-report batch: grading and shade-lot rows."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, report
from tests.test_grading import seed_rules


def test_grade_rules_by_style(factory: Cli) -> None:
    before = report(factory, "grade-rules-by-style")["rows"]
    assert before == [{"style": "ST-100", "rules": 0, "measurements": 0, "sizes": 0}]
    seed_rules(factory)
    factory.ok("style create", code="ST-200", name="Bare dress", category="dress", smv_minutes="20")
    rows = report(factory, "grade-rules-by-style")["rows"]
    assert rows == [
        {"style": "ST-100", "rules": 6, "measurements": 2, "sizes": 3},
        {"style": "ST-200", "rules": 0, "measurements": 0, "sizes": 0},
    ]


def test_shade_lots_report(factory: Cli) -> None:
    assert report(factory, "shade-lots")["rows"] == []
    inspect_roll_ok(factory)
    rows = report(factory, "shade-lots")["rows"]
    assert rows == [
        {
            "fabric_code": "FAB-1",
            "colour": "navy",
            "shade_lot": "S1",
            "rolls": 1,
            "inspected_m": 1500.0,
            "oldest_received": "2026-01-10",
            "age_days": 69,
        }
    ]
    listing = factory.ok("report list")
    assert listing["total"] == 112
    names = {row["name"] for row in listing["rows"]}
    assert {"grade-rules-by-style", "shade-lots"} <= names
