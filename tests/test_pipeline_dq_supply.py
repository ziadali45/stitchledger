"""Supply data-quality assertions: seeded pass, legacy rows fail."""

from __future__ import annotations

import sqlite3

import pytest
from tests.conftest import Cli, trim_stock


def _legacy(factory: Cli, sql: str) -> None:
    with sqlite3.connect(factory.db_path) as conn:
        conn.execute(sql)


def _seed_supply(factory: Cli) -> None:
    factory.ok(
        "fabric-roll inspect",
        key="R-1",
        inspected_m="1500",
        points="30",
        length_yards="1640",
        width_inches="71",
    )
    factory.reservation(metres="500")
    trim_stock(factory, 500)
    factory.create("remnant", "RM-1", metres="12.5")


# kind, summary key, legacy corruption that must fail the assertion
FAILING_ROWS = [
    ("dq_roll_rejected_reserved", "rejected_rolls_still_reserved",
     "UPDATE fabric_rolls SET status = 'rejected' WHERE code = 'R-1'"),
    ("dq_reservation_closed_order", "held_reservations_on_closed_orders",
     "UPDATE purchase_orders SET status = 'closed' WHERE code = 'PO-1'"),
    ("dq_trim_exhausted_stock", "exhausted_trim_with_quantity",
     "UPDATE trim_stock SET status = 'exhausted' WHERE code = 'TRM-1'"),
    ("dq_roll_inspected_unreceived", "inspected_rolls_without_receipt_date",
     "UPDATE fabric_rolls SET received_date = '' WHERE code = 'R-1'"),
    ("dq_remnant_rejected_roll", "available_remnants_on_rejected_rolls",
     "UPDATE fabric_rolls SET status = 'rejected' WHERE code = 'R-1'"),
    ("dq_reservation_zero_metres", "live_reservations_without_metres",
     "UPDATE reservations SET metres = '0'"),
    ("dq_roll_points_uninspected", "roll_points_without_inspected_metres",
     "UPDATE fabric_rolls SET inspected_m = '0' WHERE code = 'R-1'"),
    ("dq_shade_blank_reserved", "held_reservations_without_shade_lot",
     "UPDATE fabric_rolls SET shade_lot = '' WHERE code = 'R-1'"),
]


@pytest.mark.parametrize(("kind", "key", "corruption"), FAILING_ROWS)
def test_supply_dq_assertions(
    factory: Cli, kind: str, key: str, corruption: str
) -> None:
    _seed_supply(factory)
    clean = factory.ok("pipeline run", kind=kind, as_of="2026-05-01")
    assert clean["summary"]["assertion"] == "pass", clean
    assert clean["summary"][key] == 0
    _legacy(factory, corruption)
    failed = factory.negative("pipeline run", kind=kind, as_of="2026-05-01")
    assert failed["summary"]["assertion"] == "fail"
    assert failed["summary"][key] == 1
