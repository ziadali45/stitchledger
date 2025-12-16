"""Cut-plan efficiency board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, cut_plan, only_row


def test_cut_efficiency_efficient_plan(factory: Cli) -> None:
    cut_plan(factory)
    board = factory.ok("planning cut-efficiency", as_of="2026-03-20")
    assert board["verdict"] == "markers_efficient"
    only_row(board, mean_efficiency_bp="8200.00", below_floor=0)


def test_cut_efficiency_wasteful_plan(factory: Cli) -> None:
    cut_plan(factory, efficiency_bp=7200)
    board = factory.negative("planning cut-efficiency", as_of="2026-03-20")
    assert board["verdict"] == "markers_wasteful"
    only_row(board, below_floor=1, state="wasteful")
