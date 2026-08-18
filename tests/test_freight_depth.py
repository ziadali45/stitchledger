"""Freight consolidation simulation on the existing quote-board leaf.

The oracle enumerates every set partition of the shipments and
prices each group at its cheapest feasible container -- a brute
force independent of the production subset DP -- so the CLI
answer must match the true optimum in exact cents, with every
container inside payload, volume and deadline.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import Cli

AS_OF = date(2026, 3, 31)

# name, max_kg, max_cbm, cost_cents, transit_days
Container = tuple[str, str, str, int, int]
# code, kg, cbm, deadline
Shipment = tuple[str, str, str, str]


def spec(containers: list[Container], shipments: list[Shipment]) -> str:
    boxes = ",".join(":".join(str(part) for part in row) for row in containers)
    loads = ",".join(":".join(row) for row in shipments)
    return f"containers={boxes};shipments={loads}"


def group_cost(
    containers: list[Container], group: list[Shipment]
) -> int | None:
    kg = sum((Decimal(row[1]) for row in group), Decimal(0))
    cbm = sum((Decimal(row[2]) for row in group), Decimal(0))
    deadline = min(date.fromisoformat(row[3]) for row in group)
    fitting = [
        row[3]
        for row in containers
        if kg <= Decimal(row[1])
        and cbm <= Decimal(row[2])
        and AS_OF + timedelta(days=row[4]) <= deadline
    ]
    return min(fitting) if fitting else None


def oracle(containers: list[Container], shipments: list[Shipment]) -> int | None:
    """Minimum total cents over all partitions, or None if infeasible."""
    if not shipments:
        return 0
    first, rest = shipments[0], shipments[1:]
    best: int | None = None
    # Every group containing the first shipment, then recurse.
    for mask in range(1 << len(rest)):
        group = [first] + [rest[i] for i in range(len(rest)) if mask >> i & 1]
        remaining = [rest[i] for i in range(len(rest)) if not mask >> i & 1]
        cost = group_cost(containers, group)
        tail = oracle(containers, remaining)
        if cost is not None and tail is not None:
            total = cost + tail
            best = total if best is None else min(best, total)
    return best


def consolidate(
    factory: Cli, containers: list[Container], shipments: list[Shipment]
) -> dict:
    payload = factory.ok(
        "freight quote-board",
        as_of=AS_OF.isoformat(),
        consolidate=spec(containers, shipments),
    )
    return payload["consolidation"]


def assert_plan_matches_oracle(
    plan: dict, containers: list[Container], shipments: list[Shipment]
) -> None:
    assert plan["state"] == "optimal"
    assert plan["total_cost_cents"] == oracle(containers, shipments)
    by_code = {row[0]: row for row in shipments}
    by_name = {row[0]: row for row in containers}
    placed = [code for box in plan["containers"] for code in box["shipments"]]
    assert sorted(placed) == sorted(by_code)
    assert plan["container_count"] == len(plan["containers"])
    assert sum(box["cost_cents"] for box in plan["containers"]) == plan["total_cost_cents"]
    for box in plan["containers"]:
        option = by_name[box["container"]]
        group = [by_code[code] for code in box["shipments"]]
        assert Decimal(box["weight_kg"]) == sum(
            (Decimal(row[1]) for row in group), Decimal(0)
        )
        assert Decimal(box["weight_kg"]) <= Decimal(option[1])
        assert Decimal(box["volume_cbm"]) <= Decimal(option[2])
        assert box["cost_cents"] == group_cost(containers, group)
        assert date.fromisoformat(box["arrival_date"]) <= min(
            date.fromisoformat(row[3]) for row in group
        )
        assert box["slack_days"] >= 0
    separate = sum(
        cost
        for row in shipments
        if (cost := group_cost(containers, [row])) is not None
    )
    assert plan["separate_cost_cents"] == separate
    assert plan["saving_cents"] == separate - plan["total_cost_cents"]
    assert plan["saving_cents"] >= 0


def test_consolidation_optimum_under_weight_and_volume(factory: Cli) -> None:
    containers: list[Container] = [
        ("20ft", "10000", "30", 50001, 20),
        ("40hq", "26000", "70", 90003, 20),
    ]
    shipments: list[Shipment] = [
        ("S1", "9000", "25", "2026-05-01"),
        ("S2", "9000", "25", "2026-05-01"),
        ("S3", "7000", "18", "2026-05-01"),
        ("S4", "1500", "4", "2026-05-01"),
    ]
    plan = consolidate(factory, containers, shipments)
    assert_plan_matches_oracle(plan, containers, shipments)
    # Hand check: three shipments share the 40hq and the fourth
    # rides a 20ft; no grouping beats 90003+50001, cents exact.
    assert plan["total_cost_cents"] == 90003 + 50001
    assert plan["separate_cost_cents"] == 4 * 50001
    assert plan["saving_cents"] == 60000
    assert plan["total_cost_usd"] == "1400.04"


def test_consolidation_deadline_forces_fast_container(factory: Cli) -> None:
    containers: list[Container] = [
        ("slow", "26000", "70", 80000, 25),
        ("fast", "10000", "30", 120000, 5),
    ]
    shipments: list[Shipment] = [
        ("URGENT", "8000", "20", "2026-04-08"),
        ("S2", "9000", "25", "2026-05-10"),
        ("S3", "9000", "25", "2026-05-10"),
    ]
    plan = consolidate(factory, containers, shipments)
    assert_plan_matches_oracle(plan, containers, shipments)
    # URGENT cannot ride the slow box (arrives 2026-04-25); S2+S3
    # share one slow box instead of two.
    assert plan["total_cost_cents"] == 120000 + 80000
    urgent_box = next(
        box for box in plan["containers"] if "URGENT" in box["shipments"]
    )
    assert urgent_box["container"] == "fast"
    assert urgent_box["arrival_date"] == "2026-04-05"
    assert urgent_box["slack_days"] == 3


def test_consolidation_volume_binds_before_weight(factory: Cli) -> None:
    containers: list[Container] = [
        ("20ft", "28000", "33", 60000, 18),
        ("40hq", "26500", "76", 100000, 18),
    ]
    shipments: list[Shipment] = [
        ("BULKY", "2000", "40", "2026-05-01"),
        ("DENSE", "24000", "10", "2026-05-01"),
        ("LIGHT", "1000", "30", "2026-05-01"),
    ]
    plan = consolidate(factory, containers, shipments)
    assert_plan_matches_oracle(plan, containers, shipments)
    # BULKY needs the 40hq by volume alone; DENSE+LIGHT fit a 20ft
    # by weight (25000kg) and volume (40cbm over 33 -- no), so the
    # oracle, not intuition, is the assertion above.
    bulky_box = next(
        box for box in plan["containers"] if "BULKY" in box["shipments"]
    )
    assert bulky_box["container"] == "40hq"
    assert Decimal(bulky_box["volume_utilisation_pct"]) > Decimal(
        bulky_box["weight_utilisation_pct"]
    )


def test_consolidation_infeasible_names_unplaceable(factory: Cli) -> None:
    containers: list[Container] = [("20ft", "10000", "30", 50000, 20)]
    shipments: list[Shipment] = [
        ("OK", "5000", "10", "2026-05-01"),
        ("HEAVY", "12000", "10", "2026-05-01"),
        ("LATE", "1000", "2", "2026-04-05"),
    ]
    plan = consolidate(factory, containers, shipments)
    assert oracle(containers, shipments) is None
    assert plan["state"] == "infeasible"
    assert plan["unplaceable"] == ["HEAVY", "LATE"]
    assert plan["containers"] == []
    assert plan["total_cost_cents"] is None
    assert plan["saving_cents"] is None


def test_consolidation_off_by_default_and_writes_nothing(factory: Cli) -> None:
    def row_counts() -> dict[str, int]:
        with sqlite3.connect(factory.db_path) as conn:
            tables = [
                str(row[0])
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            ]
            return {
                table: conn.execute(
                    f"SELECT COUNT(*) FROM {table}"  # noqa: S608
                ).fetchone()[0]
                for table in tables
            }

    before = row_counts()
    plain = factory.ok("freight quote-board", as_of=AS_OF.isoformat())
    assert plain["consolidation"] is None
    plan = consolidate(
        factory,
        [("20ft", "10000", "30", 50000, 20)],
        [("S1", "5000", "10", "2026-05-01")],
    )
    assert plan["state"] == "optimal"
    assert plan["saving_cents"] == 0
    assert row_counts() == before


def test_consolidation_refuses_malformed_specs(factory: Cli) -> None:
    bad_specs = [
        "shipments=S1:1:1:2026-05-01",
        "containers=20ft:10000:30:50000;shipments=S1:1:1:2026-05-01",
        "containers=20ft:10000:30:50000:20;shipments=S1:1:1:2026-05-01,S1:2:2:2026-05-01",
        "containers=20ft:10000:30:50000:20;shipments=S1:0:1:2026-05-01",
        "containers=20ft:10000:30:-5:20;shipments=S1:1:1:2026-05-01",
        "boxes=20ft:10000:30:50000:20;shipments=S1:1:1:2026-05-01",
    ]
    for bad in bad_specs:
        payload = factory.unusable(
            "freight quote-board", as_of=AS_OF.isoformat(), consolidate=bad
        )
        assert isinstance(payload, dict), bad
        assert payload["error"] in {
            "bad_consolidate_spec",
            "out_of_range",
            "bad_integer",
        }, bad
