"""Inspection backlog board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_inspection_backlog_moving_when_fresh(factory: Cli) -> None:
    factory.inspection(code="INS-1", kind="inline", lot_size=100, aql="2.5")
    factory.inspection(code="INS-2", kind="final", lot_size=1000, aql="2.5")
    backlog = factory.ok("quality inspection-backlog", as_of="2026-03-20")
    assert backlog["verdict"] == "backlog_moving"
    assert backlog["open_inspections"] == 2
    kinds = {row["kind"]: row for row in backlog["rows"]}
    assert kinds["inline"]["pending_results"] == 1
    assert kinds["final"]["lot_pieces"] == 1000


def test_inspection_backlog_stale_after_a_week(factory: Cli) -> None:
    factory.inspection(code="INS-1", kind="final", lot_size=1000, aql="2.5")
    backlog = factory.negative("quality inspection-backlog", as_of="2027-03-20")
    assert backlog["verdict"] == "backlog_stale"
    assert backlog["stale_inspections"] == 1
    (final_row,) = backlog["rows"]
    assert final_row["state"] == "stale"
    assert final_row["oldest_days"] > 7
