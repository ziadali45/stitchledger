"""Reservation expiry board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, only_row, reserve


def test_reservation_expiry_current_hold(factory: Cli, roll_inspected: Cli) -> None:
    reserve(factory, "RSV-1", "500")
    board = factory.ok("fabric reservation-expiry", as_of="2026-03-01")
    assert board["verdict"] == "holds_current"
    only_row(board, po="PO-1", held_m="500.000")


def test_reservation_expiry_at_risk_near_ship(factory: Cli, roll_inspected: Cli) -> None:
    reserve(factory, "RSV-1", "500")
    board = factory.negative("fabric reservation-expiry", as_of="2026-03-28")
    assert board["verdict"] == "holds_at_risk"
    only_row(board, days_to_ship=4, state="at_risk")
