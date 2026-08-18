"""GSM variance board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, only_row


def test_gsm_variance_steady_single_roll(factory: Cli) -> None:
    board = factory.ok("fabric gsm-variance", as_of="2026-03-20")
    assert board["verdict"] == "gsm_steady"
    assert board["wandering"] == 0
    only_row(board, fabric_code="FAB-1", spread_pct="0.00")


def test_gsm_variance_wandering_across_rolls(factory: Cli) -> None:
    factory.fabric_roll("R-2", gsm="211")
    board = factory.negative("fabric gsm-variance", as_of="2026-03-20")
    assert board["verdict"] == "gsm_wandering"
    only_row(board, rolls=2, min_gsm=180, max_gsm=211, mean_gsm="195.50", state="wandering")
