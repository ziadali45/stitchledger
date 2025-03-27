"""Repeat rework board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, make_bundle, rework


def test_rework_repeat_isolated_single(factory: Cli) -> None:
    make_bundle(factory)
    rework(factory, "RW-1", 10, "2026-03-01")
    board = factory.ok("quality rework-repeat", as_of="2026-03-20")
    assert board["verdict"] == "rework_isolated"
    (row,) = board["rows"]
    assert row["repeat_orders"] == 0


def test_rework_repeat_systemic_same_bundle(factory: Cli) -> None:
    make_bundle(factory)
    rework(factory, "RW-1", 10, "2026-03-01")
    rework(factory, "RW-2", 8, "2026-03-10")
    board = factory.negative("quality rework-repeat", as_of="2026-03-20")
    assert board["verdict"] == "rework_systemic"
    (row,) = board["rows"]
    assert row["bundles"] == 1
    assert row["repeat_share_pct"] == "50.00"
