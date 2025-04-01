"""Cut-plan efficiency board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, cut_plan


def test_cut_efficiency_efficient_plan(factory: Cli) -> None:
    cut_plan(factory)
    board = factory.ok("planning cut-efficiency", as_of="2026-03-20")
    assert board["verdict"] == "markers_efficient"
    (row,) = board["rows"]
    assert row["mean_efficiency_bp"] == 8200
    assert row["below_floor"] == 0


def test_cut_efficiency_wasteful_plan(factory: Cli) -> None:
    cut_plan(factory, efficiency_bp=7200)
    board = factory.negative("planning cut-efficiency", as_of="2026-03-20")
    assert board["verdict"] == "markers_wasteful"
    (row,) = board["rows"]
    assert row["below_floor"] == 1
    assert row["state"] == "wasteful"
