"""Reservation expiry board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, reserve


def test_reservation_expiry_current_hold(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "500")
    board = factory.ok("fabric reservation-expiry", as_of="2026-03-01")
    assert board["verdict"] == "holds_current"
    (row,) = board["rows"]
    assert row["po"] == "PO-1"
    assert row["held_m"] == "500.000"


def test_reservation_expiry_at_risk_near_ship(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "500")
    board = factory.negative("fabric reservation-expiry", as_of="2026-03-28")
    assert board["verdict"] == "holds_at_risk"
    (row,) = board["rows"]
    assert row["days_to_ship"] == 4
    assert row["state"] == "at_risk"
