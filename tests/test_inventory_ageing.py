"""Inventory ageing mode: fabric/trim buckets, exact-cents provision."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from stitchledger.domain_inventory_ageing import bucket_index, provision_cents
from tests.conftest import Cli, trim_stock

# Independent oracle: the policy restated, not imported, so a rate or
# boundary change in the module fails here until restated on purpose.
LADDER = (
    (30, "0_30_days"),
    (90, "31_90_days"),
    (180, "91_180_days"),
    (365, "181_365_days"),
    (None, "over_365_days"),
)
RATES = {"fabric": (0, 500, 1500, 4000, 7500), "trim": (0, 200, 1000, 2500, 5000)}


def oracle(lots: list[tuple[str, int, int]]) -> dict[str, list[dict[str, int]]]:
    """Expected bucket rows from (kind, age_days, value_cents) lots."""
    expected: dict[str, list[dict[str, int]]] = {}
    for kind in RATES:
        rows = [{"lots": 0, "gross_cents": 0, "provision_cents": 0} for _ in LADDER]
        for lot_kind, age, value in lots:
            if lot_kind != kind:
                continue
            index = next(i for i, (limit, _) in enumerate(LADDER) if limit is None or age <= limit)
            rows[index]["lots"] += 1
            rows[index]["gross_cents"] += value
            rows[index]["provision_cents"] += (value * RATES[kind][index] + 5000) // 10000
        expected[kind] = rows
    return expected


def test_ageing_mode_matches_oracle(factory: Cli) -> None:
    today = date.today()
    as_of = today + timedelta(days=100)
    factory.fabric_roll(
        "R-2",
        shade_lot="S2",
        length_m="500",
        received_date=(today - timedelta(days=10)).isoformat(),
    )
    factory.fabric_roll(
        "R-X",
        fabric_code="FAB-X",
        shade_lot="S9",
        length_m="100",
        received_date=(today - timedelta(days=400)).isoformat(),
    )
    trim_stock(factory, 1200)
    for code in ("TRM-2", "TRM-3"):
        factory.create(
            "trim-stock", code, item_code="LBL-2", quantity=5, unit="piece", unit_cost_cents="0.05"
        )
    lots = [
        ("fabric", (as_of - date(2026, 1, 10)).days, 1500 * 200),
        ("fabric", 110, 500 * 200),
        ("fabric", 500, 0),
        ("trim", 100, 1200 * 10),
        ("trim", 100, 25),
        ("trim", 100, 25),
    ]
    board = factory.negative("fabric", "ageing", "--ageing", "--as-of", as_of.isoformat())
    assert board["mode"] == "inventory_ageing"
    assert board["verdict"] == "provision_required"
    expected = oracle(lots)
    for kind in ("fabric", "trim"):
        for row, want in zip(board[kind]["buckets"], expected[kind], strict=True):
            assert {key: row[key] for key in want} == want
            assert row["net_cents"] == row["gross_cents"] - row["provision_cents"]
        assert board[kind]["gross_cents"] == sum(r["gross_cents"] for r in expected[kind])
        assert board[kind]["provision_cents"] == sum(r["provision_cents"] for r in expected[kind])
    # Per-lot rounding: two 25-cent trim lots provision 3 + 3, not the
    # 5 a bucket-level rounding of their combined 50 cents would give.
    trim_aged = board["trim"]["buckets"][2]
    assert trim_aged["bucket"] == "91_180_days"
    assert trim_aged["provision_cents"] == 1200 + 3 + 3
    assert board["gross_cents"] == board["fabric"]["gross_cents"] + board["trim"]["gross_cents"]
    assert board["net_cents"] == board["gross_cents"] - board["provision_cents"]
    assert board["fabric"]["unpriced_lots"] == 1
    assert board["future_dated_lots"] == 0
    assert board["oldest_lots"][0]["code"] == "R-X"
    assert board["oldest_lots"][0]["age_days"] == 500


def test_default_mode_unchanged_and_fresh_ageing_current(factory: Cli) -> None:
    board = factory.ok("fabric ageing", as_of="2026-02-01")
    assert board["verdict"] == "current"
    assert "mode" not in board and "provision_cents" not in board
    assert board["buckets"][0]["value_cents"] == 300000
    aged = factory.ok("fabric ageing", ageing=True, as_of="2026-02-01")
    assert aged["verdict"] == "current"
    assert aged["gross_cents"] == 300000
    assert aged["provision_cents"] == 0
    assert aged["net_cents"] == 300000
    assert aged["trim"]["lots"] == 0


def test_future_dated_lot_counted_not_hidden(factory: Cli) -> None:
    factory.fabric_roll("R-9", shade_lot="S9", length_m="10", received_date="2027-01-01")
    board = factory.ok("fabric ageing", ageing=True, as_of="2026-02-01")
    assert board["future_dated_lots"] == 1
    assert board["fabric"]["buckets"][0]["lots"] == 2
    assert board["provision_cents"] == 0
    assert board["verdict"] == "current"


def test_bucket_boundaries_and_exact_half_up_provision() -> None:
    ages = [-1, 0, 30, 31, 90, 91, 180, 181, 365, 366]
    assert [bucket_index(age) for age in ages] == [0, 0, 0, 1, 1, 2, 2, 3, 3, 4]
    assert provision_cents(25, 1000) == 3
    assert provision_cents(15, 1000) == 2
    assert provision_cents(14, 1000) == 1
    assert provision_cents(0, 7500) == 0
    assert provision_cents(300000, 7500) == 225000
    with pytest.raises(ValueError, match="non-negative"):
        provision_cents(-1, 500)
