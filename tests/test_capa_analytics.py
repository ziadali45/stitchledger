"""CAPA ageing, repeat-finding and buyer audit-profile outcomes.

Exposure arithmetic: critical 10, major 4, minor 1, scaled by
1 + overdue_days/30. A critical action 30 days late is 20.00; a
major action 120 days late is 4 * 5 = 20.00.
"""

from __future__ import annotations

import pytest

from stitchledger.board_helpers import ageing_bucket
from stitchledger.domain_capa_analytics import severity_exposure
from tests.conftest import Cli


def finding(factory: Cli, code: str, category: str, severity: str, due: str = "2026-04-15") -> None:
    factory.audit_finding(
        code,
        category=category,
        severity=severity,
        description=f"{category} finding {code}",
        due_date=due,
    )


def action(factory: Cli, code: str, finding_code: str, due: str, owner: str) -> None:
    factory.capa_action(
        code, finding_id=finding_code, action=f"Correct {code}", owner=owner, due_date=due
    )


@pytest.mark.parametrize(
    ("days", "bucket"),
    [
        (-30, "not_due"),
        (0, "not_due"),
        (1, "1_7"),
        (7, "1_7"),
        (8, "8_30"),
        (30, "8_30"),
        (31, "31_90"),
        (90, "31_90"),
        (91, "over_90"),
    ],
)
def test_ageing_bucket_boundaries(days: int, bucket: str) -> None:
    assert ageing_bucket(days) == bucket


@pytest.mark.parametrize(
    ("severity", "days", "expected"),
    [
        ("critical", 0, "10.00"),
        ("critical", 30, "20.00"),
        ("major", 120, "20.00"),
        ("minor", 15, "1.50"),
        ("major", -10, "4.00"),
    ],
)
def test_exposure_weights(severity: str, days: int, expected: str) -> None:
    assert str(severity_exposure(severity, days)) == expected


def seeded_board(factory: Cli) -> None:
    finding(factory, "FND-1", "labour", "critical")
    finding(factory, "FND-2", "safety", "major")
    finding(factory, "FND-3", "quality", "minor")
    action(factory, "CAPA-1", "FND-1", "2026-03-01", "amina")
    action(factory, "CAPA-2", "FND-2", "2026-03-31", "amina")
    action(factory, "CAPA-3", "FND-3", "2026-04-20", "rafi")
    action(factory, "CAPA-4", "FND-2", "2025-12-01", "rafi")


def test_ageing_board_exact(factory: Cli) -> None:
    seeded_board(factory)
    ageing_board_payload = factory.negative("capa ageing-board", as_of="2026-03-31")
    assert ageing_board_payload["verdict"] == "critical_overdue"
    assert ageing_board_payload["open_actions"] == 4
    assert ageing_board_payload["overdue"] == 2
    assert ageing_board_payload["critical_overdue"] == 1
    assert ageing_board_payload["due_within_7"] == 1
    assert ageing_board_payload["buckets"] == {
        "not_due": 2,
        "1_7": 0,
        "8_30": 1,
        "31_90": 0,
        "over_90": 1,
    }
    # 20 (CAPA-1) + 4 (CAPA-2) + 1 (CAPA-3) + 20 (CAPA-4).
    assert ageing_board_payload["total_exposure"] == "45.00"
    assert [row["code"] for row in ageing_board_payload["rows"]] == [
        "CAPA-1",
        "CAPA-4",
        "CAPA-2",
        "CAPA-3",
    ]
    assert ageing_board_payload["rows"][0]["days_overdue"] == 30
    assert ageing_board_payload["rows"][0]["buyer"] == "B-01"
    owners = {row["owner"]: row for row in ageing_board_payload["owners"]}
    assert owners["amina"]["open_actions"] == 2
    assert owners["amina"]["overdue"] == 1
    assert owners["amina"]["exposure"] == "24.00"
    assert owners["rafi"]["exposure"] == "21.00"


def test_ageing_board_empty_and_due_soon(factory: Cli) -> None:
    ageing_board_payload = factory.ok("capa ageing-board", as_of="2026-03-31")
    assert ageing_board_payload["verdict"] == "clear"
    assert ageing_board_payload["open_actions"] == 0
    assert ageing_board_payload["total_exposure"] == "0.00"
    finding(factory, "FND-1", "safety", "major")
    action(factory, "CAPA-1", "FND-1", "2026-04-03", "amina")
    ageing_board_payload = factory.ok("capa ageing-board", as_of="2026-03-31")
    assert ageing_board_payload["verdict"] == "due_within_7"
    assert ageing_board_payload["due_within_7"] == 1


def test_ageing_board_excludes_done_and_verified(factory: Cli) -> None:
    seeded_board(factory)
    factory.ok("capa-action transition", key="CAPA-1", to="in_progress")
    factory.ok("capa-action transition", key="CAPA-1", to="done")
    ageing_board_payload = factory.negative("capa ageing-board", as_of="2026-03-31")
    assert ageing_board_payload["open_actions"] == 3
    assert ageing_board_payload["critical_overdue"] == 0
    assert ageing_board_payload["verdict"] == "overdue_present"
    assert ageing_board_payload["total_exposure"] == "25.00"


def test_repeat_findings_board(factory: Cli) -> None:
    # Findings are created today; the window is judged at year end so
    # the creation dates fall inside it.
    finding(factory, "FND-1", "labour", "critical")
    finding(factory, "FND-2", "labour", "major")
    finding(factory, "FND-3", "labour", "major")
    finding(factory, "FND-4", "safety", "minor")
    repeat_findings_payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert repeat_findings_payload["verdict"] == "repeat_present"
    assert repeat_findings_payload["pairs"] == 2
    assert repeat_findings_payload["repeat_pairs"] == 1
    labour, safety = repeat_findings_payload["rows"]
    assert labour["buyer"] == "B-01"
    assert labour["category"] == "labour"
    assert labour["findings"] == 3
    assert labour["critical"] == 1
    assert labour["open_findings"] == 3
    assert labour["repeat"] is True
    # Score: 3 findings * 2 + 1 critical * 5 + 3 open * 3 = 20.
    assert labour["score"] == 20
    assert safety["repeat"] is False
    assert safety["score"] == 5


def test_repeat_findings_watch_and_clear(factory: Cli) -> None:
    repeat_findings_payload = factory.ok("capa repeat-findings", as_of="2026-12-31")
    assert repeat_findings_payload["verdict"] == "clear"
    assert repeat_findings_payload["pairs"] == 0
    finding(factory, "FND-1", "documentation", "minor")
    finding(factory, "FND-2", "documentation", "minor")
    repeat_findings_payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert repeat_findings_payload["verdict"] == "watch"
    assert repeat_findings_payload["repeat_pairs"] == 0
    (repeat_findings_row,) = repeat_findings_payload["rows"]
    assert repeat_findings_row["score"] == 10


def test_repeat_findings_two_criticals_is_repeat(factory: Cli) -> None:
    finding(factory, "FND-1", "chemical", "critical")
    finding(factory, "FND-2", "chemical", "critical")
    repeat_findings_payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert repeat_findings_payload["verdict"] == "repeat_present"
    (repeat_findings_row,) = repeat_findings_payload["rows"]
    assert repeat_findings_row["repeat"] is True
    # 2 * 2 + 2 * 5 + 2 * 3 = 20.
    assert repeat_findings_row["score"] == 20


def test_repeat_findings_bad_window(factory: Cli) -> None:
    repeat_findings_payload = factory.unusable(
        "capa repeat-findings", as_of="2026-12-31", window_days=10
    )
    assert isinstance(repeat_findings_payload, dict)
    assert repeat_findings_payload["error"] == "out_of_range"


def verify_action(factory: Cli, code: str) -> None:
    factory.ok("capa-action transition", key=code, to="in_progress")
    factory.ok("capa-action transition", key=code, to="done")
    factory.ok("capa-action update", key=code, evidence="photo and log")
    factory.ok("capa-action verify", key=code)


def test_buyer_audit_profile_exact(factory: Cli) -> None:
    finding(factory, "FND-1", "labour", "critical")
    finding(factory, "FND-2", "safety", "major")
    action(factory, "CAPA-1", "FND-1", "2026-03-01", "amina")
    action(factory, "CAPA-2", "FND-2", "2026-04-30", "rafi")
    action(factory, "CAPA-3", "FND-2", "2026-03-10", "rafi")
    verify_action(factory, "CAPA-3")
    buyer_audit_payload = factory.negative("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert buyer_audit_payload["buyer"] == "B-01"
    assert buyer_audit_payload["findings"] == 2
    assert buyer_audit_payload["open_findings"] == 2
    assert buyer_audit_payload["closed_findings"] == 0
    assert buyer_audit_payload["by_severity"] == {"critical": 1, "major": 1, "minor": 0}
    assert buyer_audit_payload["capa_actions"] == 3
    assert buyer_audit_payload["verified_actions"] == 1
    assert buyer_audit_payload["open_actions"] == 2
    assert buyer_audit_payload["overdue_actions"] == 1
    assert buyer_audit_payload["closure_rate_pct"] == "33.33"
    # CAPA-1 critical 30 days late = 20; CAPA-2 major not due = 4.
    assert buyer_audit_payload["exposure"] == "24.00"
    # 100 - 12 critical - 5 major - 4 overdue + 2 verified = 81.
    assert buyer_audit_payload["audit_score"] == "81.00"
    assert buyer_audit_payload["verdict"] == "critical_overdue"


def test_buyer_audit_profile_clear(factory: Cli) -> None:
    buyer_audit_payload = factory.ok("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert buyer_audit_payload["verdict"] == "clear"
    assert buyer_audit_payload["findings"] == 0
    assert buyer_audit_payload["closure_rate_pct"] == "0.00"
    assert buyer_audit_payload["audit_score"] == "100.00"
    assert buyer_audit_payload["exposure"] == "0.00"


def test_buyer_audit_profile_open_findings(factory: Cli) -> None:
    finding(factory, "FND-1", "quality", "minor")
    action(factory, "CAPA-1", "FND-1", "2026-05-01", "amina")
    buyer_audit_payload = factory.ok("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert buyer_audit_payload["verdict"] == "open_findings"
    assert buyer_audit_payload["overdue_actions"] == 0
    # Minor findings deduct nothing in the declared score; the open
    # action still carries its base exposure of 1.
    assert buyer_audit_payload["audit_score"] == "100.00"
    assert buyer_audit_payload["exposure"] == "1.00"


def test_capa_reports(factory: Cli) -> None:
    seeded_board(factory)
    # A second action on the critical finding must not double-count it
    # in the by-buyer report's open_critical.
    action(factory, "CAPA-5", "FND-1", "2026-05-01", "amina")
    by_category = factory.ok("report run", name="findings-by-category-severity", as_of="2026-03-31")
    assert [
        (
            capa_reports_row["category"],
            capa_reports_row["severity"],
            capa_reports_row["findings"],
            capa_reports_row["open_findings"],
        )
        for capa_reports_row in by_category["rows"]
    ] == [("labour", "critical", 1, 1), ("quality", "minor", 1, 1), ("safety", "major", 1, 1)]
    by_owner = factory.ok("report run", name="capa-open-by-owner", as_of="2026-03-31")
    assert [
        (capa_reports_row["owner"], capa_reports_row["open_actions"], capa_reports_row["overdue"])
        for capa_reports_row in by_owner["rows"]
    ] == [("amina", 3, 1), ("rafi", 2, 1)]
    by_buyer = factory.ok("report run", name="audit-findings-by-buyer", as_of="2026-03-31")
    (capa_reports_row,) = by_buyer["rows"]
    assert capa_reports_row["buyer"] == "B-01"
    assert capa_reports_row["findings"] == 3
    assert capa_reports_row["open_critical"] == 1
    assert capa_reports_row["capa_actions"] == 5
    assert capa_reports_row["open_actions"] == 5


def test_closure_forecast_critical_overdue_is_at_risk(factory: Cli) -> None:
    seeded_board(factory)
    payload = factory.negative("capa closure-forecast", as_of="2026-03-31")
    assert payload["verdict"] == "closure_at_risk"
    assert payload["open_actions"] == 4
    assert payload["overdue"] == 2
    assert payload["critical_overdue"] == 1
    assert payload["due_in_horizon"] == 2
    assert payload["must_close_in_horizon"] == 4
    assert payload["required_per_week"] == "0.93"
    assert payload["capacity_gap_per_week"] == "0.00"
    assert payload["weeks_to_clear"] == "2.00"
    assert payload["projected_clear_date"] == "2026-04-14"
    assert payload["horizon_end"] == "2026-04-30"
    owners = {row["owner"]: row for row in payload["rows"]}
    assert owners["amina"]["open_actions"] == 2
    assert owners["amina"]["overdue"] == 1
    assert owners["amina"]["critical"] == 1
    assert owners["amina"]["exposure"] == "24.00"
    assert owners["rafi"]["exposure"] == "21.00"
    assert payload["rows"][0]["owner"] == "amina"


def test_closure_forecast_on_track(factory: Cli) -> None:
    finding(factory, "FND-1", "quality", "major")
    action(factory, "CAPA-1", "FND-1", "2026-04-20", "amina")
    payload = factory.ok("capa closure-forecast", as_of="2026-03-31")
    assert payload["verdict"] == "closure_on_track"
    assert payload["open_actions"] == 1
    assert payload["overdue"] == 0
    assert payload["due_in_horizon"] == 1
    assert payload["required_per_week"] == "0.23"
    assert payload["weeks_to_clear"] == "0.50"
    assert payload["projected_clear_date"] == "2026-04-03"


def test_closure_forecast_beyond_capacity(factory: Cli) -> None:
    finding(factory, "FND-1", "quality", "major")
    for index in range(10):
        action(factory, f"CAPA-{index}", "FND-1", "2026-04-05", "amina")
    payload = factory.negative(
        "capa closure-forecast", as_of="2026-03-31", horizon_days=7, closures_per_week=1
    )
    assert payload["verdict"] == "closure_beyond_capacity"
    assert payload["must_close_in_horizon"] == 10
    assert payload["required_per_week"] == "10.00"
    assert payload["capacity_gap_per_week"] == "9.00"
    assert payload["weeks_to_clear"] == "10.00"


def test_closure_forecast_clear_book(factory: Cli) -> None:
    payload = factory.ok("capa closure-forecast", as_of="2026-03-31")
    assert payload["verdict"] == "clear"
    assert payload["open_actions"] == 0
    assert payload["projected_clear_date"] is None
    assert payload["rows"] == []


def test_closure_forecast_refuses_bad_capacity(factory: Cli) -> None:
    payload = factory.unusable("capa closure-forecast", as_of="2026-03-31", closures_per_week=0)
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"
    payload = factory.unusable("capa closure-forecast", as_of="2026-03-31", horizon_days=3)
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"
