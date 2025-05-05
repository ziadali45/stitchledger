"""GSM variance board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli


def test_gsm_variance_steady_single_roll(factory: Cli) -> None:
    board = factory.ok("fabric gsm-variance", as_of="2026-03-20")
    assert board["verdict"] == "gsm_steady"
    assert board["wandering"] == 0
    (row,) = board["rows"]
    assert row["fabric_code"] == "FAB-1"
    assert row["spread_pct"] == "0.00"


def test_gsm_variance_wandering_across_rolls(factory: Cli) -> None:
    factory.fabric_roll("R-2", gsm="210", length_m="100")
    board = factory.negative("fabric gsm-variance", as_of="2026-03-20")
    assert board["verdict"] == "gsm_wandering"
    (row,) = board["rows"]
    assert row["rolls"] == 2
    assert row["min_gsm"] == 180
    assert row["max_gsm"] == 210
    assert row["state"] == "wandering"
