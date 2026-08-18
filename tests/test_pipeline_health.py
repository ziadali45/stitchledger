"""Pipeline health verdicts: stale, failing, flapping, trend.

Health used to answer only never-run versus completed, so a kind
that ran once months ago or an assertion alternating pass/fail read
as healthy. Verdicts now judge age against a stated budget, count
assertion transitions across recent runs, and trend violations.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from tests.conftest import Cli


def _row(health: dict, kind: str) -> dict:
    return next(r for r in health["kinds"] if r["kind"] == kind)


def test_fresh_passing_kind_is_ok(factory: Cli) -> None:
    factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    health = factory.negative("pipeline health")
    row = _row(health, "dq_matrix")
    assert row["verdict"] == "ok"
    assert row["age_days"] == 0
    assert row["violation_trend"] is None
    assert "dq_matrix" not in health["stale"]


def test_stale_when_age_exceeds_budget(factory: Cli) -> None:
    factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    later = (date.today() + timedelta(days=30)).isoformat()
    health = factory.negative("pipeline health", as_of=later, max_age_days=7)
    row = _row(health, "dq_matrix")
    assert row["verdict"] == "stale"
    assert row["age_days"] == 30
    assert "dq_matrix" in health["stale"]
    within = factory.negative("pipeline health", as_of=later, max_age_days=60)
    assert _row(within, "dq_matrix")["verdict"] == "ok"


def test_failing_and_rising_trend(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=400)
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    factory.purchase_order("PO-9", quantity=800)
    factory.po_line(colour="white", size="XXL", quantity=400, po_id="PO-9")
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-21")
    health = factory.negative("pipeline health")
    row = _row(health, "dq_matrix")
    assert row["verdict"] == "failing"
    assert row["violation_trend"] == "rising"
    assert "dq_matrix" in health["failing"]


def test_flapping_assertion_is_named(factory: Cli) -> None:
    # Seed lineage directly: alternating assertions are the state
    # under test, and three CLI runs cannot alternate without
    # corrupting and repairing the book between each.
    factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    with sqlite3.connect(factory.db_path) as conn:
        for assertion, violations in (("fail", 2), ("pass", 0)):
            conn.execute(
                "INSERT INTO pipeline_runs(kind, status, started_at, finished_at,"
                " summary, actor, assertion, violations)"
                " VALUES ('dq_matrix', 'completed', ?, ?, '{}', 'amina', ?, ?)",
                (f"{date.today().isoformat()}T00:00:00Z",) * 2 + (assertion, violations),
            )
    health = factory.negative("pipeline health")
    row = _row(health, "dq_matrix")
    assert row["verdict"] == "flapping"
    assert row["transitions"] == 2
    assert row["violation_trend"] == "falling"
    assert "dq_matrix" in health["flapping"]
