"""CAPA ageing, repeat-finding and buyer audit-profile outcomes.

Exposure arithmetic: critical 10, major 4, minor 1, scaled by
1 + overdue_days/30. A critical action 30 days late is 20.00; a
major action 120 days late is 4 * 5 = 20.00.
"""

from __future__ import annotations

import pytest
from tests.conftest import Cli

from stitchledger.domain_capa_analytics import _bucket, _exposure


def finding(factory: Cli, code: str, category: str, severity: str, due: str = "2026-04-15") -> None:
    factory.create(
        "audit-finding",
        code,
        category=category,
        severity=severity,
        description=f"{category} finding {code}",
        due_date=due,
    )


def action(factory: Cli, code: str, finding_code: str, due: str, owner: str) -> None:
    factory.create(
        "capa-action",
        code,
        finding_id=finding_code,
        action=f"Correct {code}",
        owner=owner,
        due_date=due,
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
    assert _bucket(days) == bucket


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
    assert str(_exposure(severity, days)) == expected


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
    payload = factory.negative("capa ageing-board", as_of="2026-03-31")
    assert payload["verdict"] == "critical_overdue"
    assert payload["open_actions"] == 4
    assert payload["overdue"] == 2
    assert payload["critical_overdue"] == 1
    assert payload["due_within_7"] == 1
    assert payload["buckets"] == {"not_due": 2, "1_7": 0, "8_30": 1, "31_90": 0, "over_90": 1}
    # 20 (CAPA-1) + 4 (CAPA-2) + 1 (CAPA-3) + 20 (CAPA-4).
    assert payload["total_exposure"] == "45.00"
    assert [row["code"] for row in payload["rows"]] == ["CAPA-1", "CAPA-4", "CAPA-2", "CAPA-3"]
    assert payload["rows"][0]["days_overdue"] == 30
    assert payload["rows"][0]["buyer"] == "B-01"
    owners = {row["owner"]: row for row in payload["owners"]}
    assert owners["amina"]["open_actions"] == 2
    assert owners["amina"]["overdue"] == 1
    assert owners["amina"]["exposure"] == "24.00"
    assert owners["rafi"]["exposure"] == "21.00"


def test_ageing_board_empty_and_due_soon(factory: Cli) -> None:
    payload = factory.ok("capa ageing-board", as_of="2026-03-31")
    assert payload["verdict"] == "clear"
    assert payload["open_actions"] == 0
    assert payload["total_exposure"] == "0.00"
    finding(factory, "FND-1", "safety", "major")
    action(factory, "CAPA-1", "FND-1", "2026-04-03", "amina")
    payload = factory.ok("capa ageing-board", as_of="2026-03-31")
    assert payload["verdict"] == "due_within_7"
    assert payload["due_within_7"] == 1


def test_ageing_board_excludes_done_and_verified(factory: Cli) -> None:
    seeded_board(factory)
    factory.ok("capa-action transition", key="CAPA-1", to="in_progress")
    factory.ok("capa-action transition", key="CAPA-1", to="done")
    payload = factory.negative("capa ageing-board", as_of="2026-03-31")
    assert payload["open_actions"] == 3
    assert payload["critical_overdue"] == 0
    assert payload["verdict"] == "overdue_present"
    assert payload["total_exposure"] == "25.00"


def test_repeat_findings_board(factory: Cli) -> None:
    # Findings are created today; the window is judged at year end so
    # the creation dates fall inside it.
    finding(factory, "FND-1", "labour", "critical")
    finding(factory, "FND-2", "labour", "major")
    finding(factory, "FND-3", "labour", "major")
    finding(factory, "FND-4", "safety", "minor")
    payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert payload["verdict"] == "repeat_present"
    assert payload["pairs"] == 2
    assert payload["repeat_pairs"] == 1
    labour, safety = payload["rows"]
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
    payload = factory.ok("capa repeat-findings", as_of="2026-12-31")
    assert payload["verdict"] == "clear"
    assert payload["pairs"] == 0
    finding(factory, "FND-1", "documentation", "minor")
    finding(factory, "FND-2", "documentation", "minor")
    payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert payload["verdict"] == "watch"
    assert payload["repeat_pairs"] == 0
    (repeat_findings_row,) = payload["rows"]
    assert repeat_findings_row["score"] == 10


def test_repeat_findings_two_criticals_is_repeat(factory: Cli) -> None:
    finding(factory, "FND-1", "chemical", "critical")
    finding(factory, "FND-2", "chemical", "critical")
    payload = factory.negative("capa repeat-findings", as_of="2026-12-31")
    assert payload["verdict"] == "repeat_present"
    (repeat_findings_row,) = payload["rows"]
    assert repeat_findings_row["repeat"] is True
    # 2 * 2 + 2 * 5 + 2 * 3 = 20.
    assert repeat_findings_row["score"] == 20


def test_repeat_findings_bad_window(factory: Cli) -> None:
    payload = factory.unusable("capa repeat-findings", as_of="2026-12-31", window_days=10)
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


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
    payload = factory.negative("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert payload["buyer"] == "B-01"
    assert payload["findings"] == 2
    assert payload["open_findings"] == 2
    assert payload["closed_findings"] == 0
    assert payload["by_severity"] == {"critical": 1, "major": 1, "minor": 0}
    assert payload["capa_actions"] == 3
    assert payload["verified_actions"] == 1
    assert payload["open_actions"] == 2
    assert payload["overdue_actions"] == 1
    assert payload["closure_rate_pct"] == "33.33"
    # CAPA-1 critical 30 days late = 20; CAPA-2 major not due = 4.
    assert payload["exposure"] == "24.00"
    # 100 - 12 critical - 5 major - 4 overdue + 2 verified = 81.
    assert payload["audit_score"] == "81.00"
    assert payload["verdict"] == "critical_overdue"


def test_buyer_audit_profile_clear(factory: Cli) -> None:
    payload = factory.ok("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert payload["verdict"] == "clear"
    assert payload["findings"] == 0
    assert payload["closure_rate_pct"] == "0.00"
    assert payload["audit_score"] == "100.00"
    assert payload["exposure"] == "0.00"


def test_buyer_audit_profile_open_findings(factory: Cli) -> None:
    finding(factory, "FND-1", "quality", "minor")
    action(factory, "CAPA-1", "FND-1", "2026-05-01", "amina")
    payload = factory.ok("buyer audit-profile", key="B-01", as_of="2026-03-31")
    assert payload["verdict"] == "open_findings"
    assert payload["overdue_actions"] == 0
    # Minor findings deduct nothing in the declared score; the open
    # action still carries its base exposure of 1.
    assert payload["audit_score"] == "100.00"
    assert payload["exposure"] == "1.00"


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
