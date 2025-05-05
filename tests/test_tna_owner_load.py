"""TNA owner-load board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_tna_owner_load_generated_plan(factory: Cli) -> None:
    factory.ok("purchase-order tna-generate", key="PO-1")
    board = factory.negative("planning tna-owner-load", as_of="2026-03-20")
    assert board["open_tasks"] > 0
    assert board["owners"] >= 1


def test_tna_owner_load_empty_book(factory: Cli) -> None:
    board = factory.ok("planning tna-owner-load", as_of="2026-03-20")
    assert board["verdict"] == "owners_balanced"
    assert board["open_tasks"] == 0
